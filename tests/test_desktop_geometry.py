from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from threading import Thread
from typing import Any

import pytest
from PIL import Image
from pydantic import ValidationError
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.desktop.protocol import (
    DESKTOP_CONTROLLER_EVENT_ADAPTER,
    DesktopControllerExecuteCommand,
    DesktopControllerShutdownCommand,
    DesktopExecutionRequest,
    DesktopExecutionResponse,
    encode_desktop_controller_message,
)


def _arguments(root: Path, geometry: list[str], *extra: str) -> list[str]:
    return [
        "batch",
        "run",
        str(root / "source.png"),
        "--model",
        "lanczos",
        "--intent",
        "faithful",
        "--domain",
        "photo",
        "--output-root",
        str(root / "evidence"),
        "--output-dir",
        str(root / "outputs"),
        *geometry,
        "--device",
        "cpu",
        "--dtype",
        "uint8",
        "--name-suffix=-delivered",
        "--output-format",
        "png",
        "--on-conflict",
        "rename",
        *extra,
        "--json",
        "--progress",
        "jsonl",
    ]


def _request(arguments: list[str], operation: str = "geometry") -> DesktopExecutionRequest:
    return DesktopExecutionRequest(operation_id=operation, arguments=arguments)


GEOMETRIES = [
    (["--scale", "2"], (16, 12)),
    (["--scale", "4.0"], (32, 24)),
    (["--width", "10"], (10, 8)),  # 7.5 rounds to even, not down.
    (["--width", "6"], (6, 4)),  # 4.5 rounds to even, unlike Math.round.
    (["--height", "9"], (12, 9)),
    (["--width", "10", "--height", "10"], (10, 10)),
    (["--long-edge", "10"], (10, 8)),
    (["--megapixels", "0.000192"], (16, 12)),
    (["--physical-width", "2.54", "--physical-unit", "cm", "--ppi", "10"], (10, 8)),
    (["--restore-1x"], (8, 6)),
]


@pytest.mark.parametrize(("geometry", "dimensions"), GEOMETRIES)
def test_desktop_geometry_preview_and_cli_produce_identical_plans_and_deliveries(
    tmp_path: Path, geometry: list[str], dimensions: tuple[int, int]
) -> None:
    Image.new("RGB", (8, 6), (20, 40, 60)).save(tmp_path / "source.png")
    preview_arguments = _arguments(tmp_path, geometry, "--dry-run")
    cli = CliRunner().invoke(app, preview_arguments)
    assert cli.exit_code == 0, cli.output
    cli_plan = json.loads(cli.stdout)["result"]["plan"]

    with _controller(tmp_path) as execute:
        preview = execute(_request(preview_arguments, "preview"))
        assert preview.exit_code == 0, preview.stderr
        desktop_plan = json.loads(preview.stdout)["result"]["plan"]
        assert desktop_plan["plan_hash"] == cli_plan["plan_hash"]
        assert desktop_plan["intent"] == cli_plan["intent"]
        assert not (tmp_path / "outputs").exists()
        assert not (tmp_path / "evidence").exists()
        item = desktop_plan["intent"]["inputs"][0]
        assert (item["target_width"], item["target_height"]) == dimensions
        response = execute(
            _request(
                _arguments(tmp_path, geometry, "--expected-plan-hash", desktop_plan["plan_hash"]),
                "render",
            )
        )

    assert response.exit_code == 0, response.stderr
    payload = json.loads(response.stdout)["result"]
    assert payload["plan_hash"] == desktop_plan["plan_hash"]
    batch = json.loads((Path(payload["batch_directory"]) / "batch.json").read_text())
    assert batch["plan_hash"] == desktop_plan["plan_hash"]
    assert batch["items"][0]["input"]["geometry"] == item["geometry"]
    assert batch["scale"] == (float(geometry[1]) if geometry[0] == "--scale" else None)
    output = Path(payload["outputs"][0])
    with Image.open(output) as image:
        assert image.size == dimensions
        if "--ppi" in geometry:
            assert image.info["dpi"] == pytest.approx((10, 10), abs=0.02)


@pytest.mark.parametrize(
    "geometry",
    [
        [],
        ["--scale", "3"],
        ["--scale", "2", "--width", "12"],
        ["--width", "10", "--long-edge", "10"],
        ["--restore-1x", "--height", "6"],
        ["--width", "0"],
        ["--height", "-1"],
        ["--long-edge", "1.5"],
        ["--width", "10.0"],
        ["--megapixels", "nan"],
        ["--megapixels", "inf"],
        ["--physical-width", "2", "--physical-unit", "cm"],
        ["--physical-width", "2", "--ppi", "10"],
        ["--physical-width", "2", "--ppi", "10", "--physical-unit", "px"],
        ["--ppi", "10", "--physical-unit", "cm"],
        ["--physical-width", "2", "--ppi", "inf", "--physical-unit", "cm"],
        ["--width", "10", "--width", "20"],
        ["--restore-1x", "--restore-1x"],
    ],
)
def test_desktop_geometry_rejects_missing_ambiguous_and_invalid_targets(
    tmp_path: Path, geometry: list[str]
) -> None:
    with pytest.raises(ValidationError):
        _request(_arguments(tmp_path, geometry, "--dry-run"))


def test_desktop_custom_execution_requires_the_preview_hash(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="requires a preview plan hash"):
        _request(_arguments(tmp_path, ["--width", "10"]))
    # Preserve existing clients' explicit 2x/4x execution contract.
    _request(_arguments(tmp_path, ["--scale", "2"]))


@pytest.mark.parametrize("expected", ["", "a" * 63, "g" * 64, "A" * 64])
def test_preview_hash_is_strict_at_both_entry_points(tmp_path: Path, expected: str) -> None:
    arguments = _arguments(tmp_path, ["--width", "10"], "--expected-plan-hash", expected)
    with pytest.raises(ValidationError):
        _request(arguments)
    cli = CliRunner().invoke(app, arguments)
    assert cli.exit_code == 2
    assert "lowercase SHA-256" in json.loads(cli.stdout)["error"]["message"]
    assert not (tmp_path / "evidence").exists()


@pytest.mark.parametrize("change", ["source", "geometry", "destination", "recipe", "quality"])
def test_stale_preview_is_refused_before_creating_evidence(tmp_path: Path, change: str) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (8, 6), (20, 40, 60)).save(source)
    arguments = _arguments(tmp_path, ["--width", "10"])
    if change == "quality":
        arguments[arguments.index("--output-format") + 1] = "jpeg"
    preview = CliRunner().invoke(app, [*arguments[:-3], "--dry-run", *arguments[-3:]])
    assert preview.exit_code == 0, preview.output
    plan = json.loads(preview.stdout)["result"]["plan"]
    if change == "source":
        Image.new("RGB", (8, 6), (70, 80, 90)).save(source)
    elif change == "geometry":
        arguments[arguments.index("--width") + 1] = "12"
    elif change == "destination":
        destination = Path(plan["intent"]["inputs"][0]["destination"])
        destination.parent.mkdir()
        destination.write_bytes(b"user-owned existing file")
    elif change == "recipe":
        arguments[arguments.index("--domain") + 1] = "archive"
    else:
        arguments[-3:-3] = ["--quality", "80"]
    arguments[-3:-3] = ["--expected-plan-hash", plan["plan_hash"]]
    with _controller(tmp_path) as execute:
        response = execute(_request(arguments))
    assert response.exit_code == 2
    assert "changed since preview" in json.loads(response.stdout)["error"]["message"]
    assert not (tmp_path / "evidence").exists()
    if change == "destination":
        assert destination.read_bytes() == b"user-owned existing file"
        assert list(destination.parent.iterdir()) == [destination]
    else:
        assert not (tmp_path / "outputs").exists()


def test_oriented_alpha_source_uses_display_dimensions_in_preview(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGBA", (8, 6), (20, 40, 60, 100)).save(source, exif=exif)
    arguments = _arguments(tmp_path, ["--height", "10"])
    with _controller(tmp_path) as execute:
        preview = execute(_request([*arguments[:-3], "--dry-run", *arguments[-3:]], "preview"))
        assert preview.exit_code == 0, preview.stderr
        plan = json.loads(preview.stdout)["result"]["plan"]
        item = plan["intent"]["inputs"][0]
        assert (item["source_width"], item["source_height"]) == (6, 8)
        assert (item["target_width"], item["target_height"]) == (8, 10)
        arguments[-3:-3] = ["--expected-plan-hash", plan["plan_hash"]]
        result = execute(_request(arguments, "render"))
        assert result.exit_code == 0, result.stderr
    with Image.open(json.loads(result.stdout)["result"]["outputs"][0]) as image:
        assert image.size == (8, 10)
        assert image.getpixel((0, 0))[3] == 100
        assert image.getexif().get(274, 1) == 1


@pytest.mark.parametrize("value", ["nan", "inf", "1e309"])
def test_cli_also_rejects_nonfinite_geometry(tmp_path: Path, value: str) -> None:
    arguments = _arguments(tmp_path, ["--megapixels", value], "--dry-run")
    cli = CliRunner().invoke(app, arguments)
    assert cli.exit_code == 2
    assert json.loads(cli.stdout)["error"]["code"] == "batch.configuration"
    assert not (tmp_path / "outputs").exists()
    assert not (tmp_path / "evidence").exists()


def test_desktop_preview_rejects_physical_webp_before_execution(tmp_path: Path) -> None:
    Image.new("RGB", (8, 6), (20, 40, 60)).save(tmp_path / "source.png")
    arguments = _arguments(
        tmp_path, ["--physical-width", "2.54", "--physical-unit", "cm", "--ppi", "10"], "--dry-run"
    )
    arguments[arguments.index("--output-format") + 1] = "webp"
    with _controller(tmp_path) as execute:
        response = execute(_request(arguments))
    assert response.exit_code == 2
    assert (
        "Physical sizing requires PNG, JPEG, or TIFF"
        in json.loads(response.stdout)["error"]["message"]
    )
    assert not (tmp_path / "outputs").exists()
    assert not (tmp_path / "evidence").exists()


@contextmanager
def _controller(root: Path) -> Iterator[Any]:
    """Exercise the real controller and children with bounded waits, no shell or server."""
    state = root / "controller"
    state.mkdir()
    process = subprocess.Popen(
        [sys.executable, "-m", "raster_upscale.desktop.controller", "--state-root", str(state)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert process.stdin is not None and process.stdout is not None
    lines: Queue[str] = Queue()

    def collect() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            lines.put(line)
        lines.put("")

    reader = Thread(target=collect, daemon=True)
    reader.start()

    def receive() -> Any:
        return DESKTOP_CONTROLLER_EVENT_ADAPTER.validate_json(lines.get(timeout=30))

    def execute(request: DesktopExecutionRequest) -> DesktopExecutionResponse:
        request_id = request.operation_id
        path = state / f"{request_id}.request.json"
        path.write_text(request.model_dump_json(), encoding="utf-8")
        command = DesktopControllerExecuteCommand(
            request_id=request_id, operation_id=request.operation_id
        )
        assert process.stdin is not None
        process.stdin.write(encode_desktop_controller_message(command) + "\n")
        process.stdin.flush()
        event = receive()
        assert event.event == "accepted"
        for _ in range(1000):
            event = receive()
            if event.event != "progress":
                break
        assert event.event == "completed", event
        assert not path.exists()
        return DesktopExecutionResponse.model_validate_json(
            (state / f"{request_id}.response.json").read_bytes()
        )

    try:
        assert receive().event == "hello"
        yield execute
        process.stdin.write(
            encode_desktop_controller_message(DesktopControllerShutdownCommand(request_id="stop"))
            + "\n"
        )
        process.stdin.flush()
        assert receive().event == "stopped"
        assert process.wait(timeout=10) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        reader.join(timeout=5)
        process.stdin.close()
        process.stdout.close()
        if process.stderr is not None:
            process.stderr.close()
