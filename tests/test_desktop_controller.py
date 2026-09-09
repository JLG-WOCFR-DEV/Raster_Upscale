from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

import pytest
from PIL import Image
from pydantic import ValidationError

from raster_upscale.desktop.controller import run_desktop_controller
from raster_upscale.desktop.protocol import (
    DESKTOP_CONTROLLER_EVENT_ADAPTER,
    DESKTOP_CONTROLLER_PROTOCOL,
    MAX_DESKTOP_CONTROLLER_LINE_BYTES,
    MAX_DESKTOP_EXECUTION_REQUEST_BYTES,
    MAX_DESKTOP_EXECUTION_RESPONSE_BYTES,
    DesktopControllerExecuteCommand,
    DesktopControllerPingCommand,
    DesktopControllerPong,
    DesktopControllerShutdownCommand,
    DesktopExecutionRequest,
    DesktopExecutionResponse,
    encode_desktop_controller_message,
)


def command(name: Literal["ping", "shutdown"], request_id: str) -> str:
    message = (
        DesktopControllerPingCommand(request_id=request_id)
        if name == "ping"
        else DesktopControllerShutdownCommand(request_id=request_id)
    )
    return encode_desktop_controller_message(message)


def test_controller_handshake_ping_and_shutdown_are_typed() -> None:
    output = io.StringIO()
    run_desktop_controller(
        input_lines=[command("ping", "probe-1"), command("shutdown", "stop-1")],
        output=output,
        process_id=42,
        controller_id="a" * 32,
    )

    events = [
        DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(line)
        for line in output.getvalue().splitlines()
    ]
    assert [event.event for event in events] == ["hello", "pong", "stopped"]
    hello = json.loads(output.getvalue().splitlines()[0])
    assert hello["protocol"] == DESKTOP_CONTROLLER_PROTOCOL
    assert hello["process_id"] == 42
    assert hello["capabilities"] == ["ping", "execute", "pause", "cancel", "shutdown"]
    assert hello["max_request_bytes"] == MAX_DESKTOP_CONTROLLER_LINE_BYTES
    assert hello["max_execution_request_bytes"] == MAX_DESKTOP_EXECUTION_REQUEST_BYTES
    assert hello["max_execution_response_bytes"] == MAX_DESKTOP_EXECUTION_RESPONSE_BYTES
    assert isinstance(events[1], DesktopControllerPong)
    assert events[1].request_id == "probe-1"


def test_controller_rejects_unknown_and_oversized_requests_without_human_stdout() -> None:
    output = io.StringIO()
    run_desktop_controller(
        input_lines=[
            '{"schema_version":1,"command":"open-network","request_id":"bad"}\n',
            "x" * (MAX_DESKTOP_CONTROLLER_LINE_BYTES + 1),
        ],
        output=output,
        process_id=42,
        controller_id="b" * 32,
    )

    payloads = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [payload["event"] for payload in payloads] == ["hello", "error", "error"]
    assert payloads[1]["code"] == "controller.invalid-command"
    assert payloads[2]["code"] == "controller.request-too-large"
    assert all(
        set(payload)
        <= {
            "schema_version",
            "protocol",
            "event",
            "controller_id",
            "process_id",
            "core_version",
            "capabilities",
            "max_request_bytes",
            "max_execution_request_bytes",
            "max_execution_response_bytes",
            "request_id",
            "operation_id",
            "code",
            "retryable",
        }
        for payload in payloads
    )


def test_controller_process_emits_handshake_before_reading_commands() -> None:
    process = subprocess.Popen(
        [sys.executable, "-m", "raster_upscale.desktop.controller"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        hello = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert hello.event == "hello"
        process.stdin.write(command("shutdown", "stop-process") + "\n")
        process.stdin.flush()
        stopped = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert stopped.event == "stopped"
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def valid_execution_request() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "operation_id": "upscale-1",
        "command": "batch.run",
        "arguments": [
            "batch",
            "run",
            "/tmp/source.png",
            "--model",
            "lanczos",
            "--intent",
            "faithful",
            "--domain",
            "photo",
            "--output-root",
            "/tmp/output/.raster-upscale-evidence",
            "--output-dir",
            "/tmp/output",
            "--scale",
            "2",
            "--device",
            "cpu",
            "--dtype",
            "uint8",
            "--name-suffix=-upscaled-2x",
            "--output-format",
            "png",
            "--on-conflict",
            "rename",
            "--json",
            "--progress",
            "jsonl",
        ],
        "environment": {},
    }


def valid_model_fetch_request() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "operation_id": "model-download-1",
        "command": "models.fetch-asset",
        "arguments": [
            "models",
            "fetch-asset",
            "mflux-seedvr2-3b",
            "seedvr2-transformer",
            "--accept-license",
            "Apache-2.0",
            "--json",
            "--progress",
            "jsonl",
        ],
        "environment": {},
    }


@pytest.mark.parametrize(
    "change", ["valid", "relative", "hash", "option", "environment", "missing"]
)
def test_delivery_execution_contract_is_fixed_and_cannot_select_an_engine(change: str) -> None:
    payload = {
        "operation_id": "delivery-1",
        "command": "export.deliveries",
        "arguments": [
            "export",
            "deliveries",
            "--request",
            "/tmp/request.json",
            "--expected-plan-hash",
            "a" * 64,
            "--json",
            "--progress",
            "jsonl",
        ],
        "environment": {},
    }
    if change == "relative":
        payload["arguments"][3] = "request.json"
    elif change == "hash":
        payload["arguments"][5] = "A" * 64
    elif change == "option":
        payload["arguments"].extend(["--model", "mflux-seedvr2-3b"])
    elif change == "environment":
        payload["environment"] = {"HF_HUB_OFFLINE": "1"}
    elif change == "missing":
        payload["arguments"].pop()
    if change == "valid":
        assert DesktopExecutionRequest.model_validate(payload).command == "export.deliveries"
    else:
        with pytest.raises(ValidationError):
            DesktopExecutionRequest.model_validate(payload)


def audition_candidate(identifier: str, label: str, sharpening: float) -> str:
    return json.dumps(
        {
            "candidate_id": identifier,
            "label": label,
            "model_id": "lanczos",
            "intent": "faithful",
            "domain": "photo",
            "device": "cpu",
            "dtype": "uint8",
            "seed": 42,
            "parameters": {"reducing_gap": 3.0, "sharpening": sharpening},
            "model_path": None,
        }
    )


def valid_audition_request() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "operation_id": "audition-1",
        "command": "audition.run",
        "arguments": [
            "audition",
            "run",
            "/tmp/source.png",
            "--cache-root",
            "/tmp/audition-cache",
            "--scale",
            "2",
            "--roi",
            "8,8,40,32",
            "--candidate",
            audition_candidate("candidate-1", "Fidèle", 0.0),
            "--candidate",
            audition_candidate("candidate-2", "Net", 0.65),
            "--json",
            "--progress",
            "jsonl",
        ],
        "environment": {},
    }


def _with_execution_option(payload: dict[str, Any], option: str, value: str) -> dict[str, Any]:
    clone = {**payload, "arguments": list(payload["arguments"])}
    clone["arguments"][-3:-3] = [option, value]
    return clone


def test_execution_request_accepts_only_the_bounded_batch_contract() -> None:
    request = DesktopExecutionRequest.model_validate(valid_execution_request())
    assert request.operation_id == "upscale-1"
    assert request.arguments[:2] == ["batch", "run"]

    invalid = valid_execution_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"][-3:-3] = ["--dry-run"]
    assert DesktopExecutionRequest.model_validate(invalid).arguments == invalid["arguments"]
    invalid["arguments"][-3:-3] = ["--model-path", "/tmp/unapproved-model"]
    with pytest.raises(ValidationError, match="not allowlisted"):
        DesktopExecutionRequest.model_validate(invalid)


def test_execution_request_accepts_repeatable_item_param_without_plan_hash() -> None:
    payload = valid_execution_request()
    payload["arguments"].insert(3, "/tmp/other.png")
    payload["arguments"][-3:-3] = [
        "--item-param",
        "item-000001:sharpening=0.65",
        "--item-param",
        "item-000002:sharpening=0.0",
    ]
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments.count("--item-param") == 2
    assert "--expected-plan-hash" not in request.arguments


def test_execution_request_refuses_malformed_or_out_of_range_item_param() -> None:
    with pytest.raises(ValidationError, match="--item-param"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-param", "item-1:sharpening=0.65"
            )
        )
    with pytest.raises(ValidationError, match="--item-param"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-param", "item-000001:reducing_gap=3.0"
            )
        )
    with pytest.raises(ValidationError, match="outside the input list"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-param", "item-000002:sharpening=0.65"
            )
        )
    duplicate = _with_execution_option(
        valid_execution_request(), "--item-param", "item-000001:sharpening=0.65"
    )
    duplicate["arguments"][-3:-3] = ["--item-param", "item-000001:sharpening=0.0"]
    with pytest.raises(ValidationError, match="must be unique"):
        DesktopExecutionRequest.model_validate(duplicate)


def test_execution_request_accepts_repeatable_item_geometry_without_plan_hash() -> None:
    payload = valid_execution_request()
    payload["arguments"].insert(3, "/tmp/other.png")
    payload["arguments"][-3:-3] = [
        "--item-geometry",
        "item-000001:scale=4",
        "--item-geometry",
        "item-000002:scale=4",
    ]
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments.count("--item-geometry") == 2
    assert "--expected-plan-hash" not in request.arguments


def test_execution_request_refuses_malformed_or_matching_item_geometry() -> None:
    with pytest.raises(ValidationError, match="--item-geometry"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(valid_execution_request(), "--item-geometry", "item-1:scale=4")
        )
    with pytest.raises(ValidationError, match="--item-geometry"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-geometry", "item-000001:scale=3"
            )
        )
    with pytest.raises(ValidationError, match="outside the input list"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-geometry", "item-000002:scale=4"
            )
        )
    with pytest.raises(ValidationError, match="differ from the batch scale"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-geometry", "item-000001:scale=2"
            )
        )
    duplicate = _with_execution_option(
        valid_execution_request(), "--item-geometry", "item-000001:scale=4"
    )
    duplicate["arguments"][-3:-3] = ["--item-geometry", "item-000001:scale=4"]
    with pytest.raises(ValidationError, match="must be unique"):
        DesktopExecutionRequest.model_validate(duplicate)


def test_execution_request_accepts_repeatable_item_format_without_plan_hash() -> None:
    payload = valid_execution_request()
    payload["arguments"].insert(3, "/tmp/other.png")
    payload["arguments"][-3:-3] = [
        "--item-format",
        "item-000001:format=jpeg",
        "--item-format",
        "item-000002:format=tiff",
    ]
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments.count("--item-format") == 2
    assert "--expected-plan-hash" not in request.arguments


def test_execution_request_refuses_malformed_or_matching_item_format() -> None:
    with pytest.raises(ValidationError, match="--item-format"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(valid_execution_request(), "--item-format", "item-1:format=jpeg")
        )
    with pytest.raises(ValidationError, match="--item-format"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-format", "item-000001:format=gif"
            )
        )
    with pytest.raises(ValidationError, match="outside the input list"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-format", "item-000002:format=jpeg"
            )
        )
    with pytest.raises(ValidationError, match="differ from the batch output format"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-format", "item-000001:format=png"
            )
        )


def test_execution_request_accepts_item_model_without_plan_hash() -> None:
    payload = _with_execution_option(
        valid_execution_request(), "--item-model", "item-000001:model=mflux-seedvr2-3b"
    )
    request = DesktopExecutionRequest.model_validate(payload)
    assert "--item-model" in request.arguments
    assert "--expected-plan-hash" not in request.arguments


def test_execution_request_refuses_malformed_or_matching_item_model() -> None:
    with pytest.raises(ValidationError, match="--item-model"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-model", "item-000001:model=realplksr-nomos"
            )
        )
    with pytest.raises(ValidationError, match="differ from the batch model"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(
                valid_execution_request(), "--item-model", "item-000001:model=lanczos"
            )
        )


def test_execution_request_accepts_item_order_permutation() -> None:
    two = valid_execution_request()
    two["arguments"][2:3] = ["/tmp/a.png", "/tmp/b.png"]
    payload = _with_execution_option(two, "--item-order", "item-000002,item-000001")
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments[request.arguments.index("--item-order") + 1] == (
        "item-000002,item-000001"
    )


def test_execution_request_refuses_incomplete_item_order() -> None:
    two = valid_execution_request()
    two["arguments"][2:3] = ["/tmp/a.png", "/tmp/b.png"]
    with pytest.raises(ValidationError, match="permutation"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(two, "--item-order", "item-000001")
        )


def test_execution_request_accepts_item_contract_instead_of_repeated_overlays() -> None:
    payload = valid_execution_request()
    payload["arguments"][-3:-3] = ["--item-contract", "/tmp/item-contract.json"]
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments[request.arguments.index("--item-contract") + 1] == (
        "/tmp/item-contract.json"
    )

    relative = valid_execution_request()
    relative["arguments"][-3:-3] = ["--item-contract", "item-contract.json"]
    with pytest.raises(ValidationError, match="absolute path"):
        DesktopExecutionRequest.model_validate(relative)

    combined = valid_execution_request()
    combined["arguments"][-3:-3] = [
        "--item-contract",
        "/tmp/item-contract.json",
        "--item-param",
        "item-000001:sharpening=0.65",
    ]
    with pytest.raises(ValidationError, match="cannot be combined"):
        DesktopExecutionRequest.model_validate(combined)


def test_execution_request_refuses_more_than_1024_arguments() -> None:
    payload = valid_execution_request()
    payload["arguments"] = ["batch"] * 1025
    with pytest.raises(ValidationError):
        DesktopExecutionRequest.model_validate(payload)


def test_execution_request_admits_single_lanczos_native16_png() -> None:
    payload = _with_execution_option(valid_execution_request(), "--bit-depth", "16")
    request = DesktopExecutionRequest.model_validate(payload)
    assert request.arguments[request.arguments.index("--bit-depth") + 1] == "16"


def test_execution_request_refuses_native16_outside_single_lanczos_lossless() -> None:
    jpeg = _with_execution_option(valid_execution_request(), "--bit-depth", "16")
    jpeg["arguments"][jpeg["arguments"].index("--output-format") + 1] = "jpeg"
    with pytest.raises(ValidationError, match="PNG and TIFF"):
        DesktopExecutionRequest.model_validate(jpeg)

    worker = _with_execution_option(valid_execution_request(), "--bit-depth", "16")
    worker["arguments"][worker["arguments"].index("--model") + 1] = "mflux-seedvr2-3b"
    worker["arguments"][worker["arguments"].index("--device") + 1] = "mlx"
    worker["arguments"][worker["arguments"].index("--dtype") + 1] = "fp16"
    with pytest.raises(ValidationError, match="requires Lanczos"):
        DesktopExecutionRequest.model_validate(worker)

    multi = _with_execution_option(valid_execution_request(), "--bit-depth", "16")
    multi["arguments"].insert(3, "/tmp/other.png")
    with pytest.raises(ValidationError, match="one source image"):
        DesktopExecutionRequest.model_validate(multi)

    physical = _with_execution_option(valid_execution_request(), "--bit-depth", "16")
    scale_at = physical["arguments"].index("--scale")
    physical["arguments"][scale_at : scale_at + 2] = [
        "--physical-width",
        "10",
        "--physical-unit",
        "cm",
        "--ppi",
        "300",
    ]
    with pytest.raises(ValidationError, match="physical PPI"):
        DesktopExecutionRequest.model_validate(physical)

    with pytest.raises(ValidationError, match="must be 8 or 16"):
        DesktopExecutionRequest.model_validate(
            _with_execution_option(valid_execution_request(), "--bit-depth", "32")
        )

    invalid = valid_execution_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"][-3:-3] = ["--dry-run"]
    assert DesktopExecutionRequest.model_validate(invalid).arguments == invalid["arguments"]
    invalid["arguments"][-3:-3] = ["--model-path", "/tmp/unapproved-model"]
    with pytest.raises(ValidationError, match="not allowlisted"):
        DesktopExecutionRequest.model_validate(invalid)


def test_execution_request_accepts_only_the_bounded_audition_contract() -> None:
    request = DesktopExecutionRequest.model_validate(valid_audition_request())
    assert request.command == "audition.run"

    invalid = valid_audition_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"].insert(-3, "--output-root")
    invalid["arguments"].insert(-3, "/tmp/escape")
    with pytest.raises(ValidationError, match="not allowlisted"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_audition_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"][invalid["arguments"].index("--roi") + 1] = "8,8,12,32"
    with pytest.raises(ValidationError, match="ROI edges"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_audition_request()
    invalid["arguments"] = list(invalid["arguments"])
    candidate_index = invalid["arguments"].index("--candidate") + 1
    candidate = json.loads(invalid["arguments"][candidate_index])
    candidate["device"] = "cuda"
    invalid["arguments"][candidate_index] = json.dumps(candidate)
    with pytest.raises(ValidationError, match="device is not allowlisted"):
        DesktopExecutionRequest.model_validate(invalid)


def test_execution_request_accepts_only_the_bounded_model_fetch_contract() -> None:
    request = DesktopExecutionRequest.model_validate(valid_model_fetch_request())
    assert request.command == "models.fetch-asset"

    invalid = valid_model_fetch_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"].insert(-3, "--cache-dir=/tmp/escape")
    with pytest.raises(ValidationError, match="model fetch arguments"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_model_fetch_request()
    invalid["environment"] = {"HF_HUB_OFFLINE": "1"}
    with pytest.raises(ValidationError, match="model fetch environment"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_model_fetch_request()
    invalid["arguments"][5] = "MIT"
    with pytest.raises(ValidationError, match="licence"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_execution_request()
    invalid["arguments"] = list(invalid["arguments"])
    invalid["arguments"][-1] = "plain"
    with pytest.raises(ValidationError, match="machine output suffix"):
        DesktopExecutionRequest.model_validate(invalid)

    invalid = valid_execution_request()
    invalid["environment"] = {"HF_HUB_OFFLINE": "0"}
    with pytest.raises(ValidationError, match="offline flag"):
        DesktopExecutionRequest.model_validate(invalid)


def test_controller_process_executes_lanczos_through_bounded_state_files(
    tmp_path: Path,
) -> None:
    state_root = tmp_path / "controller"
    state_root.mkdir()
    output_root = tmp_path / "output"
    output_root.mkdir()
    source = tmp_path / "source.png"
    Image.new("RGB", (4, 3), (20, 40, 60)).save(source)
    request_payload = valid_execution_request()
    request_payload["arguments"] = [
        str(source) if value == "/tmp/source.png" else value
        for value in request_payload["arguments"]
    ]
    request_payload["arguments"] = [
        str(output_root / ".raster-upscale-evidence")
        if value == "/tmp/output/.raster-upscale-evidence"
        else str(output_root)
        if value == "/tmp/output"
        else value
        for value in request_payload["arguments"]
    ]
    request = DesktopExecutionRequest.model_validate(request_payload)
    request_path = state_root / "execute-1.request.json"
    request_path.write_text(request.model_dump_json(), encoding="utf-8")

    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "raster_upscale.desktop.controller",
            "--state-root",
            str(state_root),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        hello = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert hello.event == "hello"
        execute = DesktopControllerExecuteCommand(
            request_id="execute-1",
            operation_id=request.operation_id,
        )
        process.stdin.write(encode_desktop_controller_message(execute) + "\n")
        process.stdin.flush()

        received: list[Any] = []
        while not received or received[-1].event not in {"completed", "error"}:
            received.append(
                DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
            )
        assert [event.event for event in received[:2]] == ["accepted", "progress"]
        assert received[-1].event == "completed"

        response_path = state_root / "execute-1.response.json"
        response = DesktopExecutionResponse.model_validate_json(response_path.read_bytes())
        assert response.operation_id == request.operation_id
        assert response.exit_code == 0
        assert json.loads(response.stdout)["status"] == "succeeded"
        assert not request_path.exists()
        assert list(output_root.glob("source-upscaled-2x.png"))

        process.stdin.write(command("shutdown", "stop-execution") + "\n")
        process.stdin.flush()
        stopped = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert stopped.event == "stopped"
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_sidecar_dispatches_only_the_fixed_cli_and_controller_modules(tmp_path: Path) -> None:
    version = subprocess.run(
        [
            sys.executable,
            "-m",
            "raster_upscale.desktop.sidecar",
            "-m",
            "raster_upscale",
            "version",
            "--json",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert version.returncode == 0
    assert json.loads(version.stdout)["result"]["version"]

    rejected = subprocess.run(
        [
            sys.executable,
            "-m",
            "raster_upscale.desktop.sidecar",
            "-m",
            "os",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert rejected.returncode == 2
    assert rejected.stdout == ""
    assert rejected.stderr == ""

    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "raster_upscale.desktop.sidecar",
            "-m",
            "raster_upscale.desktop.controller",
            "--state-root",
            str(tmp_path / "sidecar-state"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None
    assert process.stdout is not None
    try:
        hello = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert hello.event == "hello"
        process.stdin.write(command("shutdown", "stop-sidecar") + "\n")
        process.stdin.flush()
        stopped = DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(process.stdout.readline())
        assert stopped.event == "stopped"
        assert process.wait(timeout=5) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
