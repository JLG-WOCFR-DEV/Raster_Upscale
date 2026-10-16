import io
import json
import tarfile
import zipfile
from contextlib import suppress
from pathlib import Path

import pytest

from raster_upscale.runtimes import seedvr2 as runtime


def quiet(*_args):
    pass


def artifact(path, **extra):
    return {
        "filename": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": runtime.digest(path),
        **extra,
    }


def wheel(path, name, version):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name}.dist-info/METADATA", f"Name: {name}\nVersion: {version}\n")
        archive.writestr(
            f"{name}.dist-info/licenses/LICENSE", "Fixture de licence sans composant tiers."
        )


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(runtime.platform, "mac_ver", lambda: ("14.0.0", (), ""))
    root = runtime._root(tmp_path / "managed", create=True)
    payload = tmp_path / "payload"
    payload.mkdir()
    python = root / "cache/python.tar.gz"
    with tarfile.open(python, "w:gz") as archive:
        for name, content, mode in [
            ("python/bin/python3.12", b"fixture-interpreter", 0o755),
            ("python/lib/LICENSE.txt", b"Fixture licence Python", 0o644),
        ]:
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            entry.mode = mode
            archive.addfile(entry, io.BytesIO(content))
    mflux = root / "cache/mflux-0.18.0-py3-none-any.whl"
    wheel(mflux, "mflux", "0.18.0")
    core = payload / "raster_upscale-0.5.0-py3-none-any.whl"
    wheel(core, "raster-upscale", "0.5.0")
    (payload / "payload.json").write_text(
        json.dumps({"core_wheel": artifact(core, name="raster-upscale", version="0.5.0")})
    )
    recipe = {
        "schema_version": 1,
        "id": "seedvr2-mflux-0.18.0-py312-macos-arm64",
        "minimum_macos": [14, 0],
        "artifacts": [
            artifact(
                python,
                kind="python",
                name="cpython",
                version="3.12.13",
                url="https://example.test/python.tar.gz",
            ),
            artifact(
                mflux,
                kind="wheel",
                name="mflux",
                version="0.18.0",
                url="https://example.test/mflux.whl",
            ),
        ],
    }
    return root, recipe, payload


def fake_runner(arguments, **_kwargs):
    if arguments[-1] == "raster_upscale.runtimes.seedvr2_probe":
        return json.dumps({"ready_without_model_load": True, "packages": {"mflux": "0.18.0"}})
    if "-c" in arguments:
        return json.dumps({"mflux": "0.18.0", "raster-upscale": "0.5.0"})
    assert "--no-index" in arguments or arguments[-1] == "check"
    return ""


def activate(prepared, **kwargs):
    root, recipe, payload = prepared
    plan = runtime.prepared_plan(root, recipe, payload)
    return runtime.install(
        root,
        recipe,
        payload,
        accepted_license_set=plan["license_set_sha256"],
        progress=kwargs.pop("progress", quiet),
        runner=kwargs.pop("runner", fake_runner),
        **kwargs,
    )


def test_licence_required_before_any_runtime_execution(prepared):
    root, recipe, payload = prepared

    def forbidden(*args, **kwargs):
        pytest.fail("runtime executed without licence acceptance")

    with pytest.raises(runtime.RuntimeInstallError, match="acceptation explicite"):
        runtime.install(
            root, recipe, payload, accepted_license_set=None, progress=quiet, runner=forbidden
        )
    assert not (root / "active.json").exists()
    assert list((root / "instances").iterdir()) == []


def test_verified_activation_is_independent_of_payload_and_cache(prepared):
    root, recipe, payload = prepared
    active = activate(prepared)
    assert active["state"] == "verified"
    for cached in (root / "cache").iterdir():
        cached.unlink()
    assert runtime.status(root)["runtime_ready"]
    assert runtime.status(root)["source"] == "managed"


def test_cancel_before_publication_preserves_previous_runtime(prepared):
    root, recipe, payload = prepared
    first = activate(prepared)
    original = (root / "active.json").read_bytes()

    def cancel(phase, current, total, message):
        if phase == "verify" and current == 1:
            raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        activate(prepared, progress=cancel)
    assert (root / "active.json").read_bytes() == original
    assert runtime.status(root)["instance_id"] == first["instance_id"]
    assert len(list((root / "instances").iterdir())) == 1


def test_failed_probe_cannot_replace_previous_runtime(prepared):
    root, recipe, payload = prepared
    activate(prepared)
    original = (root / "active.json").read_bytes()

    def incompatible(arguments, **kwargs):
        if arguments[-1] == "raster_upscale.runtimes.seedvr2_probe":
            return json.dumps({"ready_without_model_load": False})
        return fake_runner(arguments, **kwargs)

    with pytest.raises(runtime.RuntimeInstallError, match="sonde runtime incompatible"):
        activate(prepared, runner=incompatible)
    assert (root / "active.json").read_bytes() == original
    assert len(list((root / "instances").iterdir())) == 1


def test_modified_python_is_never_ready(prepared):
    root, recipe, payload = prepared
    activate(prepared)
    python = Path(runtime.status(root)["python"])
    python.write_bytes(b"modified")
    with pytest.raises(runtime.RuntimeInstallError, match="modifiée ou incomplète"):
        runtime.status(root)


@pytest.mark.parametrize("change", ["modified", "missing", "extra"])
def test_changed_installed_module_is_never_ready(prepared, change):
    root, recipe, payload = prepared

    def with_module(arguments, **kwargs):
        python = Path(arguments[0])
        module = python.parent.parent / "lib/example.py"
        module.parent.mkdir(exist_ok=True)
        module.write_text("installed module")
        return fake_runner(arguments, **kwargs)

    activate(prepared, runner=with_module)
    python = Path(runtime.status(root)["python"])
    module = python.parent.parent / "lib/example.py"
    if change == "modified":
        module.write_text("modified")
    elif change == "missing":
        module.unlink()
    else:
        module.with_name("unexpected.py").write_text("extra")
    with pytest.raises(runtime.RuntimeInstallError, match="fichiers installés"):
        runtime.status(root)


def test_bytecode_generated_during_normal_execution_is_not_source_corruption(prepared):
    root, recipe, payload = prepared
    activate(prepared)
    python = Path(runtime.status(root)["python"])
    cache = python.parent.parent / "lib/__pycache__"
    cache.mkdir(parents=True)
    (cache / "example.cpython-312.pyc").write_bytes(b"fixture bytecode")
    assert runtime.status(root)["runtime_ready"]


def test_changed_license_set_prevents_subprocess_execution(prepared):
    root, recipe, payload = prepared

    def forbidden(*args, **kwargs):
        pytest.fail("runtime executed with stale licence acceptance")

    with pytest.raises(runtime.RuntimeInstallError, match="acceptation explicite"):
        runtime.install(
            root, recipe, payload, accepted_license_set="0" * 64, progress=quiet, runner=forbidden
        )


def test_corrupt_embedded_core_cannot_execute_the_new_python(prepared):
    root, recipe, payload = prepared
    (payload / "raster_upscale-0.5.0-py3-none-any.whl").write_bytes(b"corrupt")

    def forbidden(*args, **kwargs):
        pytest.fail("runtime executed with corrupt payload")

    with pytest.raises(runtime.RuntimeInstallError, match="roue embarquée"):
        runtime.install(
            root, recipe, payload, accepted_license_set=None, progress=quiet, runner=forbidden
        )


def test_failed_offline_pip_preserves_previous_runtime(prepared):
    root, recipe, payload = prepared
    activate(prepared)
    original = (root / "active.json").read_bytes()

    def failed(arguments, **kwargs):
        raise runtime.RuntimeInstallError("pip fixture failure")

    with pytest.raises(runtime.RuntimeInstallError, match="pip fixture"):
        activate(prepared, runner=failed)
    assert (root / "active.json").read_bytes() == original
    assert runtime.status(root)["runtime_ready"]


def test_removal_refuses_an_active_inference_and_preserves_foreign_files(prepared):
    import fcntl

    root, recipe, payload = prepared
    activate(prepared)
    foreign = root / "instances/not-owned"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("propriétaire")
    with (root / "operation.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        with pytest.raises(runtime.RuntimeInstallError, match="occupé"):
            runtime.remove(root, recipe)
        assert runtime.status(root)["runtime_ready"]
    runtime.remove(root, recipe)
    removed = runtime.status(root)
    assert not removed["runtime_ready"]
    assert removed["state"] == "missing"
    assert removed["last_operation"]["state"] == "removed"
    runtime.remove(root, recipe)
    assert runtime.status(root)["state"] == "missing"
    assert (foreign / "keep.txt").read_text() == "propriétaire"


def test_incompatible_host_refused_before_download(prepared, monkeypatch):
    root, recipe, payload = prepared
    monkeypatch.setattr(runtime.platform, "machine", lambda: "x86_64")
    with pytest.raises(runtime.RuntimeInstallError, match="arm64 natif"):
        runtime.prepare(root, recipe, payload, quiet)


def test_archive_cannot_escape_the_installation(tmp_path):
    source = tmp_path / "unsafe.tar.gz"
    instance = tmp_path / "instance"
    instance.mkdir()
    with tarfile.open(source, "w:gz") as archive:
        member = tarfile.TarInfo("python/../../outside")
        member.size = 3
        archive.addfile(member, io.BytesIO(b"bad"))
    with pytest.raises((runtime.RuntimeInstallError, tarfile.FilterError)):
        runtime._extract_python(source, instance)
    assert not (tmp_path / "outside").exists()


def test_embedded_complete_license_is_collected_with_metadata_provenance(tmp_path):
    source = tmp_path / "metadata-license.whl"
    text = "MIT License\n Copyright fixture\n Permission is hereby granted, free of charge, to any person obtaining a copy of this software.\n The above copyright notice shall be included."
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(
            "example.dist-info/METADATA", f"Name: example\nVersion: 1\nLicense: {text}\n\n"
        )
    _, notices = runtime.archive_facts(source, "wheel")
    assert notices == [{"path": "example.dist-info/METADATA#License", "text": text}]


def test_license_label_alone_is_insufficient(tmp_path):
    source = tmp_path / "label-only.whl"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(
            "example.dist-info/METADATA", "Name: example\nVersion: 1\nLicense: MIT\n\n"
        )
    with pytest.raises(runtime.RuntimeInstallError, match="notices de licence absentes"):
        runtime.archive_facts(source, "wheel")


def test_hash_mismatch_is_removed_before_extraction(tmp_path, monkeypatch):
    root = runtime._root(tmp_path / "managed", create=True)
    expected = tmp_path / "expected.whl"
    expected.write_bytes(b"expected")
    info = artifact(expected, url="https://example.test/runtime.whl")

    class Response(io.BytesIO):
        headers = {}
        status = 200

        def geturl(self):
            return info["url"]

    monkeypatch.setattr(runtime, "open_download", lambda *args, **kwargs: Response(b"corrupt!"))
    with pytest.raises(runtime.RuntimeInstallError, match="SHA-256 runtime invalide"):
        runtime.fetch_artifact(root, info, quiet)
    assert list((root / "cache").iterdir()) == []


def test_dangling_partial_link_never_creates_a_file_outside_the_cache(tmp_path, monkeypatch):
    root = runtime._root(tmp_path / "managed", create=True)
    expected = tmp_path / "expected.whl"
    expected.write_bytes(b"verified archive")
    info = artifact(expected, url="https://example.test/runtime.whl")
    foreign = tmp_path / "foreign-missing-file"
    partial = root / "cache/expected.whl.part"
    partial.symlink_to(foreign)

    class Response(io.BytesIO):
        headers = {}
        status = 200

        def geturl(self):
            return info["url"]

    monkeypatch.setattr(
        runtime, "open_download", lambda *args, **kwargs: Response(expected.read_bytes())
    )
    try:
        result = runtime.fetch_artifact(root, info, quiet)
    finally:
        assert not foreign.exists()
    assert result.read_bytes() == expected.read_bytes()
    assert not partial.is_symlink()


def test_interrupted_download_resumes_only_its_hashed_prefix(tmp_path, monkeypatch):
    root = runtime._root(tmp_path / "managed", create=True)
    data = b"a" * 1024**2 + b"remaining"
    expected = tmp_path / "expected.whl"
    expected.write_bytes(data)
    info = artifact(expected, url="https://example.test/runtime.whl")
    calls = []

    class Response(io.BytesIO):
        headers = {"ETag": '"fixture"'}
        status = 200

        def geturl(self):
            return info["url"]

        def read(self, size):
            if self.status == 200 and self.tell():
                raise OSError("interrupted")
            return super().read(size)

    def response(request, **kwargs):
        calls.append(request)
        if len(calls) == 1:
            return Response(data)
        stream = Response(data[1024**2 :])
        stream.status = 206
        stream.headers = {"Content-Range": f"bytes {1024**2}-{len(data) - 1}/{len(data)}"}
        return stream

    monkeypatch.setattr(runtime, "open_download", response)
    with pytest.raises(OSError, match="interrupted"):
        runtime.fetch_artifact(root, info, quiet)
    assert (root / "cache/expected.whl.part").stat().st_size == 1024**2
    result = runtime.fetch_artifact(root, info, quiet)
    assert result.read_bytes() == data
    assert calls[1].get_header("Range") == f"bytes={1024**2}-"


def test_subprocess_cancellation_stops_its_process_group(tmp_path):
    import os
    import signal
    import subprocess
    import sys
    import time

    marker = tmp_path / "pids.json"
    child = tmp_path / "child.py"
    child.write_text(
        "import json,os,subprocess,sys,time\n"
        "grandchild=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])\n"
        f"open({str(marker)!r},'w').write(json.dumps([os.getpid(),grandchild.pid]))\n"
        "time.sleep(60)\n"
    )
    owner = tmp_path / "owner.py"
    owner.write_text(
        "import importlib.util,sys\n"
        f"spec=importlib.util.spec_from_file_location('installer',{runtime.__file__!r})\n"
        "module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)\n"
        f"module.run_process([sys.executable,{str(child)!r}],cwd=__import__('pathlib').Path({str(tmp_path)!r}))\n"
    )
    with (tmp_path / "owner.log").open("wb") as log:
        process = subprocess.Popen([sys.executable, str(owner)], stdout=log, stderr=log)
        pids = []
        try:
            deadline = time.monotonic() + 15
            while not marker.is_file() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert marker.is_file(), (tmp_path / "owner.log").read_text()
            pids = json.loads(marker.read_text())
            process.send_signal(signal.SIGINT)
            assert process.wait(timeout=10) != 0

            def alive(pid):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    return False
                return True

            deadline = time.monotonic() + 5
            while any(alive(pid) for pid in pids) and time.monotonic() < deadline:
                time.sleep(0.05)
            assert not any(alive(pid) for pid in pids)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            for pid in pids:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)


def test_managed_worker_holds_the_lease_even_through_a_python_alias(prepared, monkeypatch):
    import sys

    from raster_upscale.runtimes.seedvr2_lease import managed_worker_lease

    root, recipe, payload = prepared
    activate(prepared)
    python = Path(runtime.status(root)["python"])
    alias = python.with_name("python3")
    alias.symlink_to(python.name)
    # Include this normal Python-distribution alias in the fixture's seal.
    active = json.loads((root / "active.json").read_text())
    instance = python.parents[2]
    active["integrity_sha256"] = runtime._write_integrity(instance)
    receipt = json.loads((instance / "installation.json").read_text())
    receipt["integrity_sha256"] = active["integrity_sha256"]
    runtime.write_json_atomic(instance / "installation.json", receipt)
    active["receipt_sha256"] = runtime.digest(instance / "installation.json")
    runtime.write_json_atomic(root / "active.json", active)
    monkeypatch.setattr(sys, "executable", str(alias))
    with managed_worker_lease(), pytest.raises(runtime.RuntimeInstallError, match="occupé"):
        runtime.remove(root, recipe)
    runtime.remove(root, recipe)
    assert not runtime.status(root)["runtime_ready"]


def test_runtime_desktop_contract_admits_only_fixed_operations_and_exact_license(tmp_path):
    from pydantic import ValidationError

    from raster_upscale.desktop.protocol import DesktopExecutionRequest

    base = [
        "runtime",
        "seedvr2",
        "prepare",
        "--root",
        str(tmp_path),
        "--json",
        "--progress",
        "jsonl",
    ]
    request = DesktopExecutionRequest(
        operation_id="runtime-prepare", command="runtime.seedvr2.prepare", arguments=base
    )
    assert request.arguments == base
    install = [
        "runtime",
        "seedvr2",
        "install",
        "--root",
        str(tmp_path),
        "--accept-license-set",
        "a" * 64,
        "--json",
        "--progress",
        "jsonl",
    ]
    DesktopExecutionRequest(
        operation_id="runtime-install", command="runtime.seedvr2.install", arguments=install
    )
    for bad in [
        base[:4] + ["relative/root"] + base[5:],
        base[:-3] + ["--payload", str(tmp_path)] + base[-3:],
        install[:6] + ["not-a-hash"] + install[7:],
    ]:
        with pytest.raises(ValidationError):
            DesktopExecutionRequest(
                operation_id="runtime-invalid",
                command="runtime.seedvr2.install"
                if bad[2] == "install"
                else "runtime.seedvr2.prepare",
                arguments=bad,
            )
    with pytest.raises(ValidationError):
        DesktopExecutionRequest(
            operation_id="runtime-env",
            command="runtime.seedvr2.prepare",
            arguments=base,
            environment={"HF_HUB_OFFLINE": "1"},
        )


def test_runtime_cli_reports_a_missing_managed_installation_without_payload(tmp_path):
    from typer.testing import CliRunner

    from raster_upscale.cli_commands.runtimes import runtime_app

    result = CliRunner().invoke(
        runtime_app, ["seedvr2", "status", "--root", str(tmp_path / "managed"), "--json"]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["command"] == "runtime.seedvr2.status"
    assert payload["result"]["state"] == "missing"
    assert payload["result"]["runtime_ready"] is False


def test_downloading_never_follows_a_plain_http_redirect():
    request = runtime.urllib.request.Request("https://example.test/runtime.whl")
    with pytest.raises(runtime.RuntimeInstallError, match="hors HTTPS"):
        runtime._HTTPSRedirectHandler().redirect_request(
            request, None, 302, "redirect", {}, "http://example.test/runtime.whl"
        )


def test_https_trust_is_independent_of_development_certificate_paths(tmp_path, monkeypatch):
    import ssl

    from raster_upscale.network import https_context

    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "absent-homebrew-cacert.pem"))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path / "absent-homebrew-certificates"))
    context = https_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
    assert context.cert_store_stats()["x509_ca"] > 0


def test_controller_executes_the_runtime_contract_and_survives_an_unprepared_install(tmp_path):
    import time

    from raster_upscale.desktop.controller import run_desktop_controller
    from raster_upscale.desktop.protocol import DesktopExecutionRequest

    state = tmp_path / "controller"
    state.mkdir(mode=0o700)
    root = tmp_path / "managed"
    request = DesktopExecutionRequest(
        operation_id="runtime-controller",
        command="runtime.seedvr2.install",
        arguments=[
            "runtime",
            "seedvr2",
            "install",
            "--root",
            str(root),
            "--accept-license-set",
            "0" * 64,
            "--json",
            "--progress",
            "jsonl",
        ],
    )
    (state / "install-1.request.json").write_text(request.model_dump_json())
    response = state / "install-1.response.json"

    def messages():
        yield json.dumps(
            {
                "schema_version": 1,
                "command": "execute",
                "request_id": "install-1",
                "operation_id": request.operation_id,
            }
        )
        deadline = time.monotonic() + 15
        while not response.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert response.is_file()
        yield json.dumps({"schema_version": 1, "command": "ping", "request_id": "after-failure"})
        yield json.dumps({"schema_version": 1, "command": "shutdown", "request_id": "stop"})

    output = io.StringIO()
    run_desktop_controller(input_lines=messages(), output=output, state_root=state)
    events = [json.loads(line) for line in output.getvalue().splitlines()]
    assert "accepted" in [event["event"] for event in events]
    assert "completed" in [event["event"] for event in events]
    assert any(
        event["event"] == "pong" and event["request_id"] == "after-failure" for event in events
    )
    envelope = json.loads(json.loads(response.read_text())["stdout"])
    assert envelope["command"] == "runtime.seedvr2.install"
    assert envelope["status"] == "failed"
    assert envelope["error"]["code"] == "runtime.seedvr2-unavailable"
    assert not (root / "active.json").exists()


def test_controller_refuses_runtime_pause_but_can_cancel_its_child(tmp_path, monkeypatch):
    import subprocess
    import sys
    import time

    from raster_upscale.desktop.controller import _ExecutionManager, run_desktop_controller
    from raster_upscale.desktop.protocol import DesktopExecutionRequest

    def spawn_fixture(self, request):
        return subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    monkeypatch.setattr(_ExecutionManager, "_spawn", spawn_fixture)
    state = tmp_path / "controller"
    state.mkdir(mode=0o700)
    request = DesktopExecutionRequest(
        operation_id="runtime-control",
        command="runtime.seedvr2.prepare",
        arguments=[
            "runtime",
            "seedvr2",
            "prepare",
            "--root",
            str(tmp_path / "managed"),
            "--json",
            "--progress",
            "jsonl",
        ],
    )
    (state / "prepare-1.request.json").write_text(request.model_dump_json())
    response = state / "prepare-1.response.json"

    def messages():
        for command, request_id in [
            ("execute", "prepare-1"),
            ("pause", "pause-refused"),
            ("cancel", "cancel-1"),
        ]:
            yield json.dumps(
                {
                    "schema_version": 1,
                    "command": command,
                    "request_id": request_id,
                    "operation_id": request.operation_id,
                }
            )
        deadline = time.monotonic() + 15
        while not response.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert response.is_file()
        yield json.dumps({"schema_version": 1, "command": "shutdown", "request_id": "stop"})

    output = io.StringIO()
    run_desktop_controller(input_lines=messages(), output=output, state_root=state)
    events = [json.loads(line) for line in output.getvalue().splitlines()]
    rejected = next(event for event in events if event.get("request_id") == "pause-refused")
    assert rejected["event"] == "error"
    assert rejected["code"] == "controller.execution-request-invalid"
    cancelled = next(event for event in events if event.get("request_id") == "cancel-1")
    assert cancelled["event"] == "signalled" and cancelled["signal"] == "cancel"
    assert json.loads(response.read_text())["exit_code"] != 0
