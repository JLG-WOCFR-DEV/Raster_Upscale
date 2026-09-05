from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError
from test_desktop_geometry import _arguments, _controller, _request
from typer.testing import CliRunner

from raster_upscale.batch.naming import render_output_name, validate_name_template
from raster_upscale.batch.schema import BatchRecord
from raster_upscale.cli import app
from raster_upscale.desktop.protocol import DesktopExecutionRequest


@pytest.mark.parametrize("template", [
    "", "../{name}", "{name}/a", "{name}\\a", ".hidden", "CON", "nul.txt",
    "COM1", "LPT²", "{name}.", "{name} ", "{name}:x", "{width:04d}",
    "{name.__class__}", "{name!r}", "{{name}}", "{date}", "{name}\x00", "a\n",
    "a\u202eb", "é" * 101,
])
def test_rejects_unsafe_templates(template: str) -> None:
    with pytest.raises(ValueError):
        validate_name_template(template)


def test_naming_is_literal_portable_and_uses_resolved_geometry() -> None:
    assert render_output_name(
        "{index}-{name}-{width}x{height}", name="e\u0301te{width}",
        width=10, height=8, index=2, extension=".jpg",
    ) == "0002-éte{width}-10x8.jpg"
    with pytest.raises(ValueError):
        render_output_name("{name}", name="a" * 239, width=1, height=1, index=1, extension=".png")
    with pytest.raises(ValueError):
        render_output_name("{name}", name="CON", width=1, height=1, index=1, extension=".png")


def test_template_controller_preview_execution_and_history(tmp_path: Path) -> None:
    Image.new("RGB", (8, 6), "red").save(tmp_path / "source.png")
    naming = ["--name-template", "{index}-{name}-{width}x{height}"]
    with _controller(tmp_path) as execute:
        preview = execute(_request(_arguments(tmp_path, ["--width", "10"], *naming, "--dry-run")))
        assert preview.exit_code == 0, preview.stderr
        plan = json.loads(preview.stdout)["result"]["plan"]
        assert not (tmp_path / "outputs").exists()
        assert plan["intent"]["inputs"][0]["destination"].endswith("0001-source-10x8.png")
        response = execute(_request(_arguments(
            tmp_path, ["--width", "10"], *naming, "--expected-plan-hash", plan["plan_hash"]
        ), "render"))
        assert response.exit_code == 0, response.stderr
    result = json.loads(response.stdout)["result"]
    output = Path(result["outputs"][0])
    assert output.name == "0001-source-10x8.png"
    assert Image.open(output).size == (10, 8)
    record = BatchRecord.model_validate_json((Path(result["batch_directory"]) / "batch.json").read_text())
    assert record.name_template == naming[1]
    assert record.schema_version == 6
    assert record.plan_hash == plan["plan_hash"]
    legacy = record.model_dump(mode="json")
    legacy.update(schema_version=5, name_template=None)
    assert BatchRecord.model_validate(legacy).name_template is None
    assert legacy["schema_version"] == 5  # Migration never mutates old evidence.


def test_templates_need_a_confirmed_plan_even_at_2x(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        DesktopExecutionRequest(operation_id="no-preview", arguments=_arguments(
            tmp_path, ["--scale", "2"], "--name-template", "{name}-{width}"
        ))


@pytest.mark.parametrize("change", ["template", "collision"])
def test_plan_invalidates_without_creating_any_delivery(tmp_path: Path, change: str) -> None:
    Image.new("RGB", (8, 6), "red").save(tmp_path / "source.png")
    cli = CliRunner()
    args = _arguments(tmp_path, ["--scale", "2"], "--name-template", "{name}-{width}")
    preview = cli.invoke(app, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    plan = json.loads(preview.stdout)["result"]["plan"]
    destination = Path(plan["intent"]["inputs"][0]["destination"])
    if change == "template":
        args[args.index("{name}-{width}")] = "{name}-{height}"
    else:
        destination.parent.mkdir()
        destination.write_bytes(b"keep-existing")
    result = cli.invoke(app, [*args, "--expected-plan-hash", plan["plan_hash"]])
    assert result.exit_code != 0
    assert not (tmp_path / "evidence").exists()
    if change == "collision":
        assert destination.read_bytes() == b"keep-existing"
        assert list(destination.parent.iterdir()) == [destination]
    else:
        assert not destination.exists()


def test_duplicate_batch_names_fail_before_execution(tmp_path: Path) -> None:
    for name in ("source", "second"):
        Image.new("RGB", (8, 6)).save(tmp_path / f"{name}.png")
    args = _arguments(tmp_path, ["--scale", "2"], "--name-template", "{width}-{height}", "--dry-run")
    args.insert(3, str(tmp_path / "second.png"))
    result = CliRunner().invoke(app, args)
    assert result.exit_code != 0
    assert "collision" in result.output
    assert not (tmp_path / "outputs").exists()
