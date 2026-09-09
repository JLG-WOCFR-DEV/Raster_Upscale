from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError
from typer.testing import CliRunner

from raster_upscale.batch.item_contract import (
    MAX_ITEM_CONTRACT_BYTES,
    DesktopItemContract,
    load_item_contract,
)
from raster_upscale.cli import app


def _payload(result) -> dict:
    assert result.exception is None, result.output
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def _failure_payload(result, *, exit_code: int) -> dict:
    assert result.exit_code == exit_code, result.output
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def test_item_contract_rejects_more_than_two_hundred_order_ids() -> None:
    order = [f"item-{index:06d}" for index in range(1, 202)]
    with pytest.raises(ValidationError, match="exceeds 200"):
        DesktopItemContract(item_order=order)


def test_item_contract_rejects_more_than_eight_hundred_overlays() -> None:
    overlays = ["item-000001:sharpening=0.0"] * 801
    with pytest.raises(ValidationError, match="exceed the bounded"):
        DesktopItemContract(item_param=overlays)


def test_load_item_contract_rejects_oversized_file(tmp_path: Path) -> None:
    path = tmp_path / "huge.json"
    path.write_bytes(b"{" + b"x" * (MAX_ITEM_CONTRACT_BYTES) + b"}")
    assert path.stat().st_size > MAX_ITEM_CONTRACT_BYTES
    with pytest.raises(ValueError, match="exceeds"):
        load_item_contract(path)


def test_cli_item_contract_is_exclusive_of_overlay_flags(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    contract = tmp_path / "contract.json"
    contract.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "item_order": ["item-000002", "item-000001"],
                "item_format": ["item-000002:format=jpeg"],
            }
        ),
        encoding="utf-8",
    )
    failure = _failure_payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(inputs),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "batch-runs"),
                "--output-dir",
                str(tmp_path / "outputs"),
                "--item-contract",
                str(contract),
                "--item-param",
                "item-000001:sharpening=0.0",
                "--json",
                "--dry-run",
            ],
        ),
        exit_code=2,
    )
    assert "cannot be combined" in failure["error"]["message"]
    assert not (tmp_path / "batch-runs").exists()


def test_cli_item_contract_applies_two_hundred_overlays_on_dry_run(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for index in range(200):
        Image.new("RGB", (8, 6), (index % 256, 20, 30)).save(inputs / f"img-{index:03d}.png")
    contract = tmp_path / "contract.json"
    contract.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "item_param": [f"item-{index:06d}:sharpening=0.0" for index in range(1, 201)],
            }
        ),
        encoding="utf-8",
    )
    result = _payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(inputs),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "batch-runs"),
                "--output-dir",
                str(tmp_path / "outputs"),
                "--item-contract",
                str(contract),
                "--json",
                "--dry-run",
            ],
        )
    )
    assert result["result"]["dry_run"] is True
    assert len(result["result"]["effective_items"]) == 200
    assert result["result"]["plan"]["intent"]["pipeline"]["inference_lanes"] == 1
    assert not (tmp_path / "batch-runs").exists()


def test_cli_item_contract_dry_run_transports_three_overlay_families(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for index in range(200):
        Image.new("RGB", (8, 6), (index % 256, 20, 30)).save(inputs / f"img-{index:03d}.png")
    param = [f"item-{index:06d}:sharpening=0.65" for index in range(1, 201) if index % 3 == 1]
    geometry = [f"item-{index:06d}:scale=4" for index in range(1, 201) if index % 3 == 2]
    formats = [f"item-{index:06d}:format=jpeg" for index in range(1, 201) if index % 3 == 0]
    contract = tmp_path / "contract.json"
    contract.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "item_param": param,
                "item_geometry": geometry,
                "item_format": formats,
            }
        ),
        encoding="utf-8",
    )
    result = _payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(inputs),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "batch-runs"),
                "--output-dir",
                str(tmp_path / "outputs"),
                "--item-contract",
                str(contract),
                "--json",
                "--dry-run",
            ],
        )
    )
    effective = result["result"]["effective_items"]
    assert len(effective) == 200
    assert len(param) + len(geometry) + len(formats) == 200
    jpeg_items = [item for item in effective if item["delivery_spec"]["format"] == "jpeg"]
    scaled = [item for item in effective if item["target_width"] == 32]
    assert len(jpeg_items) == len(formats)
    assert len(scaled) == len(geometry)
    assert result["result"]["plan"]["intent"]["pipeline"]["inference_lanes"] == 1
    assert not (tmp_path / "batch-runs").exists()


def test_cli_item_contract_executes_effective_order_and_jpeg_name(tmp_path: Path) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(inputs / "a.png")
    Image.new("RGB", (8, 6), (40, 50, 60)).save(inputs / "b.png")
    contract = tmp_path / "contract.json"
    contract.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "item_order": ["item-000002", "item-000001"],
                "item_format": ["item-000002:format=jpeg"],
            }
        ),
        encoding="utf-8",
    )
    result = _payload(
        CliRunner().invoke(
            app,
            [
                "batch",
                "run",
                str(inputs),
                "--model",
                "lanczos",
                "--device",
                "cpu",
                "--dtype",
                "uint8",
                "--scale",
                "2",
                "--output-root",
                str(tmp_path / "batch-runs"),
                "--output-dir",
                str(tmp_path / "outputs"),
                "--item-contract",
                str(contract),
                "--json",
            ],
        )
    )
    record = json.loads(
        (Path(result["result"]["batch_directory"]) / "batch.json").read_text(encoding="utf-8")
    )
    assert [item["input"]["item_id"] for item in record["items"]] == [
        "item-000002",
        "item-000001",
    ]
    assert Path(record["items"][0]["delivered_output"]).suffix == ".jpg"
    assert Path(record["items"][1]["delivered_output"]).suffix == ".png"
