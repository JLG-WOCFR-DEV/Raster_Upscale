from __future__ import annotations

import io
import subprocess
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from PIL import Image, ImageCms

from raster_upscale.workers import pisasr_persistent as pisa
from raster_upscale.workers.protocol import (
    PersistentCommand,
    WorkerGeometry,
    WorkerRequest,
    WorkerStatus,
    encode_persistent_message,
    read_response,
    write_request,
)


def _load_command(tmp_path: Path, **updates: object) -> PersistentCommand:
    payload: dict[str, object] = {
        "event": "load",
        "model_id": "pisasr",
        "session_directory": str(tmp_path),
        "device": "cuda",
        "dtype": "fp16",
        "seed": 7,
        "parameters": {},
        "manifest": {"implementation": {"revision": "abc123"}},
    }
    payload.update(updates)
    return PersistentCommand.model_validate(payload)


def _worker_request(tmp_path: Path, *, request_id: str = "request-1") -> WorkerRequest:
    return WorkerRequest(
        protocol_version=2,
        request_id=request_id,
        model_id="pisasr",
        input_path=str(tmp_path / "input.png"),
        output_path=str(tmp_path / "output.png"),
        run_directory=str(tmp_path),
        device="cuda",
        dtype="fp16",
        seed=7,
        geometry=WorkerGeometry(
            source_width=8,
            source_height=8,
            target_width=32,
            target_height=32,
            effective_scale_x=4,
            effective_scale_y=4,
        ),
    )


def test_pisasr_configuration_helpers_validate_precision_paths_and_arguments(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoint = tmp_path / "checkpoint.pkl"
    checkpoint.write_bytes(b"fixture")
    sd21 = tmp_path / "sd21"
    sd21.mkdir()
    command = _load_command(tmp_path, model_path=str(checkpoint))

    assert pisa._resolve_precision(None) == "fp16"
    assert pisa._resolve_precision("auto") == "fp16"
    assert pisa._resolve_precision("bf16") == "bf16"
    with pytest.raises(pisa.PiSAConfigurationError, match="unsupported"):
        pisa._resolve_precision("uint8")
    assert pisa._checkpoint_path(command) == checkpoint
    monkeypatch.setenv("RASTER_UPSCALE_PISASR_CHECKPOINT", str(checkpoint))
    with pytest.raises(pisa.PiSAConfigurationError, match="pass --model-path"):
        pisa._checkpoint_path(_load_command(tmp_path))
    monkeypatch.setenv("PISA_TEST_DIRECTORY", str(sd21))
    assert pisa._required_directory("PISA_TEST_DIRECTORY") == sd21

    args = pisa._build_upstream_args(
        sd21,
        checkpoint,
        {
            "mode": "default",
            "color_fix": "none",
            "process_size": 768,
            "lambda_pix": 0.5,
            "lambda_sem": 1.5,
        },
        precision="bf16",
        seed=11,
    )
    assert args.default is True
    assert args.align_method == "nofix"
    assert args.process_size == 768
    assert args.mixed_precision == "bf16"
    assert args.lambda_pix == 0.5
    assert args.lambda_sem == 1.5


def test_pisasr_engine_rejects_non_cuda_before_loading_dependencies(tmp_path: Path) -> None:
    with pytest.raises(pisa.PiSAConfigurationError, match="requires CUDA"):
        pisa.PiSAEngine(_load_command(tmp_path, device="cpu"))


def test_pisasr_runtime_and_receipt_resolve_the_same_cuda_device(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "pisasr-repository"
    sd21 = tmp_path / "sd21"
    checkpoint = tmp_path / "checkpoint.pkl"
    repository.mkdir()
    sd21.mkdir()
    checkpoint.write_bytes(b"fixture")
    monkeypatch.setenv("RASTER_UPSCALE_PISASR_REPO", str(repository))
    monkeypatch.setenv("RASTER_UPSCALE_PISASR_SD21", str(sd21))

    fake_torch = ModuleType("torch")
    fake_torch.version = SimpleNamespace(cuda="13.0")
    fake_torch.manual_seed = lambda _seed: None
    fake_torch.cuda = SimpleNamespace(
        is_available=lambda: True,
        get_device_name=lambda _index: "Fixture RTX",
        manual_seed_all=lambda _seed: None,
        reset_peak_memory_stats=lambda: None,
        synchronize=lambda: None,
        empty_cache=lambda: None,
    )
    torchvision = ModuleType("torchvision")
    transforms = ModuleType("torchvision.transforms")
    tv_functional = ModuleType("torchvision.transforms.functional")
    torchvision.__path__ = []
    transforms.__path__ = []
    transforms.functional = tv_functional
    torchvision.transforms = transforms
    upstream = ModuleType("pisasr")

    class FakePiSASR:
        def __init__(self, _args: object) -> None:
            self.evaluating = False

        def set_eval(self) -> None:
            self.evaluating = True

    upstream.PiSASR_eval = FakePiSASR
    src_package = ModuleType("src")
    my_utils = ModuleType("src.my_utils")
    wavelet = ModuleType("src.my_utils.wavelet_color_fix")
    src_package.__path__ = []
    my_utils.__path__ = []
    wavelet.adain_color_fix = lambda *, target, source: target
    wavelet.wavelet_color_fix = lambda *, target, source: target
    for name, module in (
        ("torch", fake_torch),
        ("torchvision", torchvision),
        ("torchvision.transforms", transforms),
        ("torchvision.transforms.functional", tv_functional),
        ("pisasr", upstream),
        ("src", src_package),
        ("src.my_utils", my_utils),
        ("src.my_utils.wavelet_color_fix", wavelet),
    ):
        monkeypatch.setitem(pisa.sys.modules, name, module)

    receipt_arguments: dict[str, object] = {}
    receipt = SimpleNamespace(model_dump=lambda **_kwargs: {})

    def collect_receipt(**kwargs: object) -> SimpleNamespace:
        receipt_arguments.update(kwargs)
        return receipt

    monkeypatch.setattr(pisa, "collect_hardware_receipt", collect_receipt)
    monkeypatch.setattr(pisa, "_git_revision", lambda _repository: None)
    monkeypatch.setattr(pisa, "_resolved_model_revision", lambda _directory: None)
    monkeypatch.setattr(pisa, "_cuda_driver_version", lambda: "610.62")
    monkeypatch.setattr(
        pisa,
        "fingerprint_path",
        lambda *_args, **_kwargs: SimpleNamespace(),
    )
    monkeypatch.setattr(pisa, "runtime_provenance_payload", lambda **_kwargs: {})
    command = _load_command(
        tmp_path,
        model_path=str(checkpoint),
        manifest={
            "model": {"implementation": {"revision": ""}},
            "runtime": {
                "id": "pisasr-pytorch",
                "framework": "pytorch",
                "execution": "external-worker",
                "conversion": {},
                "cache": {},
            },
        },
    )
    original_directory = Path.cwd()
    original_sys_path = list(pisa.sys.path)
    try:
        engine = pisa.PiSAEngine(command)
    finally:
        pisa.os.chdir(original_directory)
        pisa.sys.path[:] = original_sys_path

    assert engine.runtime_resolution["device"] == "cuda:0"
    assert receipt_arguments["resolved_device"] == "cuda:0"
    assert engine.runtime_resolution["device"] == receipt_arguments["resolved_device"]


def test_pisasr_run_request_writes_success_and_failure_responses(tmp_path: Path) -> None:
    request_path = tmp_path / "request.json"
    response_path = tmp_path / "response.json"
    request = _worker_request(tmp_path)
    write_request(request_path, request)

    class SuccessfulEngine:
        request_count = 1

        def infer(self, received: WorkerRequest):
            return Path(received.output_path), {"gpu_peak_memory_mb": 12.5}, ["fixture"]

    status = pisa._run_request(
        SuccessfulEngine(),
        request_path,
        response_path,
        request.request_id,
    )
    response = read_response(response_path)
    assert status is WorkerStatus.SUCCEEDED
    assert response.status is WorkerStatus.SUCCEEDED
    assert response.metrics["gpu_peak_memory_mb"] == 12.5

    status = pisa._run_request(
        SuccessfulEngine(),
        request_path,
        response_path,
        "wrong-id",
    )
    response = read_response(response_path)
    assert status is WorkerStatus.FAILED
    assert response.error is not None
    assert response.error.type == "ValueError"


def test_pisasr_infer_contract_with_mocked_torch_runtime(tmp_path: Path) -> None:
    input_path = tmp_path / "input.png"
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (8, 8), (20, 30, 40)).save(input_path, icc_profile=profile)
    request = _worker_request(tmp_path).model_copy(
        update={"parameters": {"color_fix": "adain"}}
    )
    color_calls: list[tuple[tuple[int, int], tuple[int, int]]] = []

    class FakeTensor:
        def unsqueeze(self, _dimension: int):
            return self

        def cuda(self):
            return self

        def cpu(self):
            return self

        def __mul__(self, _value: float):
            return self

        def __sub__(self, _value: float):
            return self

        def __add__(self, _value: float):
            return self

        def __getitem__(self, _index: int):
            return self

    class NoGrad:
        def __enter__(self):
            return None

        def __exit__(self, *_args: object) -> None:
            return None

    class FakeModel:
        def __call__(self, _default: bool, _control: FakeTensor, *, prompt: str):
            assert prompt == ""
            return 0.25, FakeTensor()

    cuda = SimpleNamespace(
        reset_peak_memory_stats=lambda: None,
        synchronize=lambda: None,
        max_memory_allocated=lambda: 16 * 1024 * 1024,
        manual_seed_all=lambda _seed: None,
        empty_cache=lambda: None,
    )
    fake_torch = SimpleNamespace(
        cuda=cuda,
        manual_seed=lambda _seed: None,
        no_grad=NoGrad,
        clip=lambda tensor, _minimum, _maximum: tensor,
    )
    engine = object.__new__(pisa.PiSAEngine)
    engine.torch = fake_torch
    engine.tv_functional = SimpleNamespace(to_tensor=lambda _image: FakeTensor())
    engine.transforms = SimpleNamespace(
        ToPILImage=lambda: lambda _tensor: Image.new("RGB", (64, 64), (50, 60, 70))
    )
    engine.adain_color_fix = lambda *, target, source: (
        color_calls.append((target.size, source.size)) or target
    )
    engine.wavelet_color_fix = lambda *, target, source: target
    engine.args = SimpleNamespace(
        process_size=64,
        default=False,
        latent_tiled_size=96,
        latent_tiled_overlap=32,
        vae_encoder_tiled_size=1024,
        vae_decoder_tiled_size=224,
    )
    engine.model = FakeModel()
    engine.parameters = dict(request.parameters)
    engine.requested_dtype = "fp16"
    engine.dtype_name = "fp16"
    engine.seed = 7
    engine.request_count = 0

    output_path, metrics, warnings = engine.infer(request)

    assert output_path.is_file()
    with Image.open(output_path) as result:
        assert result.size == (32, 32)
        assert result.info.get("icc_profile") == profile
    assert color_calls == [((64, 64), (64, 64))]
    assert metrics["upstream_inference_seconds"] == 0.25
    assert metrics["gpu_peak_memory_bytes"] == 16 * 1024 * 1024
    assert metrics["gpu_peak_memory_mb"] == 16.0
    assert metrics["input_was_pre_enlarged"] is True
    assert metrics["persistent_request_index"] == 1
    assert warnings and "CUDA-only" in warnings[0]
    engine.close()
    assert not hasattr(engine, "model")


def test_pisasr_main_loads_and_shuts_down_with_engine_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    created = []

    class FixtureEngine:
        request_count = 0
        closed = False

        def __init__(self, command: PersistentCommand) -> None:
            created.append(command)

        def metrics(self) -> dict[str, object]:
            return {"engine": "fixture"}

        def close(self) -> None:
            self.closed = True

    commands = [
        _load_command(tmp_path),
        PersistentCommand(event="shutdown"),
    ]
    monkeypatch.setattr(pisa, "PiSAEngine", FixtureEngine)
    monkeypatch.setattr(pisa, "_emit", events.append)
    monkeypatch.setattr(
        pisa.sys,
        "stdin",
        io.StringIO("\n".join(encode_persistent_message(command) for command in commands)),
    )

    pisa.main()

    assert len(created) == 1
    assert [event.event for event in events] == ["ready", "stopped"]
    assert events[0].metrics == {"engine": "fixture"}


def test_pisasr_git_revision_and_seed_helpers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        pisa.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(stdout="deadbeef\n"),
    )
    assert pisa._git_revision(tmp_path) == "deadbeef"

    def fail_git(*_args: object, **_kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(pisa.subprocess, "run", fail_git)
    assert pisa._git_revision(tmp_path) is None

    monkeypatch.setattr(
        pisa.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(stdout="590.1\n590.1\n"),
    )
    assert pisa._cuda_driver_version() == "590.1"

    monkeypatch.setattr(pisa.subprocess, "run", fail_git)
    assert pisa._cuda_driver_version() is None

    calls: list[tuple[str, int]] = []
    fake_torch = SimpleNamespace(
        manual_seed=lambda seed: calls.append(("cpu", seed)),
        cuda=SimpleNamespace(manual_seed_all=lambda seed: calls.append(("cuda", seed))),
    )
    pisa._seed_everything(fake_torch, 23)
    assert calls == [("cpu", 23), ("cuda", 23)]
