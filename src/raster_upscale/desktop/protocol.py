from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from raster_upscale.audition.schema import (
    MAX_AUDITION_ROI_EDGE,
    MIN_AUDITION_ROI_EDGE,
    AuditionExecutionCandidate,
    PixelRect,
)
from raster_upscale.batch.geometry import GeometryMode
from raster_upscale.batch.naming import validate_name_template
from raster_upscale.contracts.machine import ProgressEvent, StartedEvent
from raster_upscale.desktop.geometry import validate_desktop_geometry

DESKTOP_CONTROLLER_PROTOCOL: Final = "raster-upscale-desktop-controller"
DESKTOP_CONTROLLER_SCHEMA_VERSION: Final = 1
MAX_DESKTOP_CONTROLLER_LINE_BYTES: Final = 64 * 1024
MAX_DESKTOP_EXECUTION_REQUEST_BYTES: Final = 1024 * 1024
MAX_DESKTOP_EXECUTION_RESPONSE_BYTES: Final = 8 * 1024 * 1024
MAX_DESKTOP_EXECUTION_STDERR_BYTES: Final = 64 * 1024
# 200 inputs + flags fixes restent sous ce plafond. Tous les overlays à 200 items
# dépassent argv ; le pont desktop émet alors `--item-contract` (JSON ≤ 256 KiB)
# au lieu d’empiler des `--item-*` répétés.
MAX_DESKTOP_EXECUTION_ARGUMENTS: Final = 1024
MAX_DESKTOP_EXECUTION_ARGUMENT_BYTES: Final = 4096

DesktopRequestId = Annotated[
    str,
    Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$"),
]
DesktopOperationId = Annotated[
    str,
    Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$"),
]
DesktopControllerCapability = Literal["ping", "execute", "pause", "cancel", "shutdown"]
DesktopEnvironmentKey = Literal[
    "RASTER_UPSCALE_MFLUX_PYTHON",
    "RASTER_UPSCALE_MFLUX_MODEL_PATH",
    "HF_HUB_OFFLINE",
    "TRANSFORMERS_OFFLINE",
    "HF_HUB_DISABLE_TELEMETRY",
]

_VALUE_OPTIONS: Final = frozenset(
    {
        "--model",
        "--intent",
        "--domain",
        "--output-root",
        "--output-dir",
        "--scale",
        "--width",
        "--height",
        "--long-edge",
        "--megapixels",
        "--physical-width",
        "--physical-height",
        "--physical-unit",
        "--ppi",
        "--expected-plan-hash",
        "--name-template",
        "--device",
        "--dtype",
        "--seed",
        "--param",
        "--output-format",
        "--quality",
        "--bit-depth",
        "--on-conflict",
        "--resume",
        "--rerun-item",
        "--item-param",
        "--item-geometry",
        "--item-format",
        "--item-model",
        "--item-order",
        "--item-contract",
        "--progress",
    }
)
_BOOLEAN_OPTIONS: Final = frozenset(
    {"--preserve-tree", "--flatten", "--json", "--dry-run", "--restore-1x"}
)
_REPEATABLE_OPTIONS: Final = frozenset(
    {
        "--param",
        "--rerun-item",
        "--item-param",
        "--item-geometry",
        "--item-format",
        "--item-model",
    }
)
_ITEM_PARAM_VALUE: Final = re.compile(r"^item-[0-9]{6}:sharpening=(?:0(?:\.0)?|0\.65)$")
_ITEM_GEOMETRY_VALUE: Final = re.compile(r"^item-[0-9]{6}:scale=[24]$")
_ITEM_FORMAT_VALUE: Final = re.compile(r"^item-[0-9]{6}:format=(?:png|jpeg|webp|tiff)$")
_ITEM_MODEL_VALUE: Final = re.compile(r"^item-[0-9]{6}:model=(?:lanczos|mflux-seedvr2-3b)$")
_ITEM_ORDER_VALUE: Final = re.compile(r"^item-[0-9]{6}(?:,item-[0-9]{6})*$")
_REQUIRED_OPTIONS: Final = frozenset(
    {
        "--model",
        "--intent",
        "--domain",
        "--output-root",
        "--output-dir",
        "--device",
        "--dtype",
        "--name-suffix",
        "--output-format",
        "--on-conflict",
        "--json",
        "--progress",
    }
)
_AUDITION_VALUE_OPTIONS: Final = frozenset(
    {
        "--cache-root",
        "--scale",
        "--roi",
        "--candidate",
        "--context-pixels",
        "--progress",
    }
)
_AUDITION_REQUIRED_OPTIONS: Final = frozenset(
    {"--cache-root", "--scale", "--roi", "--candidate", "--json", "--progress"}
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DesktopControllerPingCommand(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    command: Literal["ping"] = "ping"
    request_id: DesktopRequestId


class DesktopControllerShutdownCommand(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    command: Literal["shutdown"] = "shutdown"
    request_id: DesktopRequestId


class DesktopControllerExecuteCommand(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    command: Literal["execute"] = "execute"
    request_id: DesktopRequestId
    operation_id: DesktopOperationId


class DesktopControllerSignalCommand(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    command: Literal["pause", "cancel"]
    request_id: DesktopRequestId
    operation_id: DesktopOperationId


DesktopControllerCommand: TypeAlias = Annotated[
    DesktopControllerPingCommand
    | DesktopControllerShutdownCommand
    | DesktopControllerExecuteCommand
    | DesktopControllerSignalCommand,
    Field(discriminator="command"),
]
DESKTOP_CONTROLLER_COMMAND_ADAPTER: TypeAdapter[DesktopControllerCommand] = TypeAdapter(
    DesktopControllerCommand
)


class DesktopExecutionRequest(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    operation_id: DesktopOperationId
    command: Literal[
        "audition.run",
        "batch.run",
        "models.fetch-asset",
        "export.deliveries",
        "runtime.seedvr2.prepare",
        "runtime.seedvr2.install",
    ] = "batch.run"
    arguments: list[
        Annotated[str, Field(min_length=1, max_length=MAX_DESKTOP_EXECUTION_ARGUMENT_BYTES)]
    ] = Field(min_length=3, max_length=MAX_DESKTOP_EXECUTION_ARGUMENTS)
    environment: dict[DesktopEnvironmentKey, str] = Field(default_factory=dict, max_length=5)

    @model_validator(mode="after")
    def validate_execution_contract(self) -> DesktopExecutionRequest:
        if self.command in {"runtime.seedvr2.prepare", "runtime.seedvr2.install"}:
            return self._validate_runtime_contract()
        if self.command == "export.deliveries":
            return self._validate_delivery_contract()
        if self.command == "models.fetch-asset":
            return self._validate_model_fetch_contract()
        if self.command == "audition.run":
            return self._validate_audition_contract()

        arguments = self.arguments
        if arguments[:2] != ["batch", "run"]:
            raise ValueError("desktop execution only supports batch run")
        if arguments[-3:] != ["--json", "--progress", "jsonl"]:
            raise ValueError("desktop execution requires the machine output suffix")

        option_start = next(
            (index for index, value in enumerate(arguments[2:], start=2) if value.startswith("--")),
            len(arguments),
        )
        inputs = arguments[2:option_start]
        if not 1 <= len(inputs) <= 200:
            raise ValueError("desktop execution requires between 1 and 200 inputs")
        if any(not Path(value).is_absolute() for value in inputs):
            raise ValueError("desktop execution inputs must be absolute paths")

        values: dict[str, list[str]] = {}
        flags: set[str] = set()
        index = option_start
        while index < len(arguments):
            option = arguments[index]
            if option.startswith("--name-suffix="):
                if option == "--name-suffix=":
                    raise ValueError("desktop execution requires a non-empty name suffix")
                if "--name-suffix" in flags:
                    raise ValueError("desktop execution options must not be repeated")
                flags.add("--name-suffix")
                index += 1
                continue
            if option in _BOOLEAN_OPTIONS:
                if option in flags:
                    raise ValueError("desktop execution options must not be repeated")
                flags.add(option)
                index += 1
                continue
            if option not in _VALUE_OPTIONS:
                raise ValueError(f"desktop execution option is not allowlisted: {option}")
            if index + 1 >= len(arguments) or arguments[index + 1].startswith("--"):
                raise ValueError(f"desktop execution option requires a value: {option}")
            value = arguments[index + 1]
            if option not in _REPEATABLE_OPTIONS and option in values:
                raise ValueError("desktop execution options must not be repeated")
            values.setdefault(option, []).append(value)
            flags.add(option)
            index += 2

        missing = sorted(_REQUIRED_OPTIONS - flags)
        if missing:
            raise ValueError(f"desktop execution options are missing: {', '.join(missing)}")
        if {"--preserve-tree", "--flatten"} <= flags:
            raise ValueError("desktop execution tree options are mutually exclusive")
        if values["--progress"] != ["jsonl"]:
            raise ValueError("desktop execution progress must use JSONL")
        geometry = validate_desktop_geometry(values, flags)
        if "--bit-depth" in values:
            bit_depth = values["--bit-depth"][0]
            if bit_depth == "16":
                if len(inputs) != 1:
                    raise ValueError("desktop native16 execution admits one source image")
                if values["--model"] != ["lanczos"]:
                    raise ValueError("desktop native16 execution requires Lanczos")
                if values["--output-format"] not in (["png"], ["tiff"]):
                    raise ValueError("desktop native16 execution admits PNG and TIFF only")
                if geometry.mode is GeometryMode.PHYSICAL:
                    raise ValueError("desktop native16 execution refuses physical PPI geometry")
            elif bit_depth != "8":
                raise ValueError("desktop execution bit depth must be 8 or 16")
        if (
            (geometry.mode != "scale" or "--name-template" in values)
            and "--dry-run" not in flags
            and "--expected-plan-hash" not in values
        ):
            raise ValueError("desktop custom geometry execution requires a preview plan hash")
        if "--name-template" in values:
            validate_name_template(values["--name-template"][0])
        if "--expected-plan-hash" in values:
            expected_hash = values["--expected-plan-hash"][0]
            if len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
                raise ValueError("desktop execution expected plan hash must be lowercase SHA-256")
        if values["--model"] not in (["lanczos"], ["mflux-seedvr2-3b"]):
            raise ValueError("desktop execution model is not allowlisted")
        if values["--intent"] not in (
            ["faithful"],
            ["restore"],
            ["creative-experimental"],
        ):
            raise ValueError("desktop execution intent is not allowlisted")
        if values["--domain"] not in (
            ["photo"],
            ["portrait"],
            ["document-text"],
            ["illustration-screen"],
            ["archive"],
        ):
            raise ValueError("desktop execution domain is not allowlisted")
        if values["--device"] not in (["cpu"], ["mlx"]):
            raise ValueError("desktop execution device is not allowlisted")
        if values["--dtype"] not in (["uint8"], ["fp16"], ["fp16-q8"]):
            raise ValueError("desktop execution dtype is not allowlisted")
        if values["--output-format"] not in (["png"], ["jpeg"], ["webp"], ["tiff"]):
            raise ValueError("desktop execution output format is not allowlisted")
        if values["--on-conflict"] not in (
            ["fail"],
            ["skip"],
            ["rename"],
            ["overwrite"],
        ):
            raise ValueError("desktop execution conflict policy is not allowlisted")

        for option in ("--output-root", "--output-dir", "--resume"):
            if option in values and not Path(values[option][0]).is_absolute():
                raise ValueError(f"desktop execution path must be absolute: {option}")
        if "--quality" in values:
            try:
                quality = int(values["--quality"][0])
            except ValueError as error:
                raise ValueError("desktop execution quality must be an integer") from error
            if not 1 <= quality <= 100:
                raise ValueError("desktop execution quality must be between 1 and 100")
        if "--seed" in values:
            try:
                int(values["--seed"][0])
            except ValueError as error:
                raise ValueError("desktop execution seed must be an integer") from error
        self._validate_item_parameter_overlays(inputs, values)
        self._validate_item_geometry_overlays(inputs, values)
        self._validate_item_format_overlays(inputs, values)
        self._validate_item_model_overlays(inputs, values)
        self._validate_item_order(inputs, values)
        self._validate_item_contract(values)

        self._validate_environment_contract()
        return self

    def _validate_runtime_contract(self) -> DesktopExecutionRequest:
        action = self.command.rsplit(".", 1)[1]
        args = self.arguments
        expected_length = 8 if action == "prepare" else 10
        if (
            len(args) != expected_length
            or args[:4] != ["runtime", "seedvr2", action, "--root"]
            or args[-3:] != ["--json", "--progress", "jsonl"]
        ):
            raise ValueError("desktop runtime arguments are not allowlisted")
        if not Path(args[4]).is_absolute():
            raise ValueError("desktop runtime root must be absolute")
        if action == "install" and (
            args[5] != "--accept-license-set" or re.fullmatch(r"[0-9a-f]{64}", args[6]) is None
        ):
            raise ValueError("desktop runtime requires the exact approved licence-set SHA-256")
        if self.environment:
            raise ValueError("desktop runtime cannot configure an inference environment")
        return self

    def _validate_item_parameter_overlays(
        self,
        inputs: list[str],
        values: dict[str, list[str]],
    ) -> None:
        overlays = values.get("--item-param")
        if not overlays:
            return
        seen: set[str] = set()
        for raw in overlays:
            if _ITEM_PARAM_VALUE.fullmatch(raw) is None:
                raise ValueError(
                    "desktop execution --item-param must be item-000001:sharpening=0.0 or 0.65"
                )
            item_id = raw.split(":", 1)[0]
            if item_id in seen:
                raise ValueError("desktop execution --item-param ids must be unique")
            seen.add(item_id)
            index = int(item_id.rsplit("-", 1)[1])
            if index < 1 or index > len(inputs):
                raise ValueError("desktop execution --item-param id is outside the input list")

    def _validate_item_geometry_overlays(
        self,
        inputs: list[str],
        values: dict[str, list[str]],
    ) -> None:
        overlays = values.get("--item-geometry")
        if not overlays:
            return
        batch_scale = values.get("--scale", [None])[0]
        seen: set[str] = set()
        for raw in overlays:
            if _ITEM_GEOMETRY_VALUE.fullmatch(raw) is None:
                raise ValueError(
                    "desktop execution --item-geometry must be item-000001:scale=2 or scale=4"
                )
            item_id, _, rest = raw.partition(":")
            if item_id in seen:
                raise ValueError("desktop execution --item-geometry ids must be unique")
            seen.add(item_id)
            index = int(item_id.rsplit("-", 1)[1])
            if index < 1 or index > len(inputs):
                raise ValueError("desktop execution --item-geometry id is outside the input list")
            overlay_scale = rest.rsplit("=", 1)[1]
            if overlay_scale == batch_scale:
                raise ValueError(
                    "desktop execution --item-geometry must differ from the batch scale"
                )

    def _validate_item_format_overlays(
        self,
        inputs: list[str],
        values: dict[str, list[str]],
    ) -> None:
        overlays = values.get("--item-format")
        if not overlays:
            return
        batch_format = values.get("--output-format", [None])[0]
        seen: set[str] = set()
        for raw in overlays:
            if _ITEM_FORMAT_VALUE.fullmatch(raw) is None:
                raise ValueError(
                    "desktop execution --item-format must be item-000001:format=png|jpeg|webp|tiff"
                )
            item_id, _, rest = raw.partition(":")
            if item_id in seen:
                raise ValueError("desktop execution --item-format ids must be unique")
            seen.add(item_id)
            index = int(item_id.rsplit("-", 1)[1])
            if index < 1 or index > len(inputs):
                raise ValueError("desktop execution --item-format id is outside the input list")
            overlay_format = rest.rsplit("=", 1)[1]
            if overlay_format == batch_format:
                raise ValueError(
                    "desktop execution --item-format must differ from the batch output format"
                )

    def _validate_item_model_overlays(
        self,
        inputs: list[str],
        values: dict[str, list[str]],
    ) -> None:
        overlays = values.get("--item-model")
        if not overlays:
            return
        batch_model = values.get("--model", [None])[0]
        seen: set[str] = set()
        for raw in overlays:
            if _ITEM_MODEL_VALUE.fullmatch(raw) is None:
                raise ValueError(
                    "desktop execution --item-model must be item-000001:model=lanczos or "
                    "mflux-seedvr2-3b"
                )
            item_id, _, rest = raw.partition(":")
            if item_id in seen:
                raise ValueError("desktop execution --item-model ids must be unique")
            seen.add(item_id)
            index = int(item_id.rsplit("-", 1)[1])
            if index < 1 or index > len(inputs):
                raise ValueError("desktop execution --item-model id is outside the input list")
            overlay_model = rest.rsplit("=", 1)[1]
            if overlay_model == batch_model:
                raise ValueError("desktop execution --item-model must differ from the batch model")

    def _validate_item_order(
        self,
        inputs: list[str],
        values: dict[str, list[str]],
    ) -> None:
        raw_values = values.get("--item-order")
        if not raw_values:
            return
        if len(raw_values) != 1:
            raise ValueError("desktop execution --item-order must be a single permutation")
        raw = raw_values[0]
        if _ITEM_ORDER_VALUE.fullmatch(raw) is None:
            raise ValueError("desktop execution --item-order must be item-000001,item-000002,...")
        ordered = raw.split(",")
        if len(ordered) != len(set(ordered)):
            raise ValueError("desktop execution --item-order ids must be unique")
        expected = {f"item-{index:06d}" for index in range(1, len(inputs) + 1)}
        if set(ordered) != expected or len(ordered) != len(inputs):
            raise ValueError(
                "desktop execution --item-order must be a permutation of the assigned item ids"
            )

    def _validate_item_contract(self, values: dict[str, list[str]]) -> None:
        raw_values = values.get("--item-contract")
        if not raw_values:
            return
        if len(raw_values) != 1:
            raise ValueError("desktop execution --item-contract must be a single file")
        path = Path(raw_values[0])
        if not path.is_absolute():
            raise ValueError("desktop execution --item-contract must be an absolute path")
        overlay_options = (
            "--item-param",
            "--item-geometry",
            "--item-format",
            "--item-model",
            "--item-order",
        )
        if any(option in values for option in overlay_options):
            raise ValueError(
                "desktop execution --item-contract cannot be combined with overlay flags"
            )

    def _validate_delivery_contract(self) -> DesktopExecutionRequest:
        args = self.arguments
        if (
            len(args) != 9
            or args[:3] != ["export", "deliveries", "--request"]
            or args[4] != "--expected-plan-hash"
            or args[-3:] != ["--json", "--progress", "jsonl"]
        ):
            raise ValueError("desktop delivery arguments are not allowlisted")
        if not Path(args[3]).is_absolute():
            raise ValueError("desktop delivery request must be an absolute local path")
        if len(args[5]) != 64 or any(c not in "0123456789abcdef" for c in args[5]):
            raise ValueError("desktop delivery execution requires an approved lowercase SHA-256")
        if self.environment:
            raise ValueError("desktop deliveries cannot configure an inference environment")
        return self

    def _validate_environment_contract(self) -> None:
        for key, value in self.environment.items():
            if len(value.encode("utf-8")) > MAX_DESKTOP_EXECUTION_ARGUMENT_BYTES:
                raise ValueError(f"desktop execution environment value is too large: {key}")
            if key in {"RASTER_UPSCALE_MFLUX_PYTHON", "RASTER_UPSCALE_MFLUX_MODEL_PATH"}:
                if not Path(value).is_absolute():
                    raise ValueError(f"desktop execution environment path must be absolute: {key}")
            elif value != "1":
                raise ValueError(f"desktop execution offline flag must equal 1: {key}")

    def _validate_audition_contract(self) -> DesktopExecutionRequest:
        arguments = self.arguments
        if arguments[:2] != ["audition", "run"]:
            raise ValueError("desktop audition arguments are not allowlisted")
        if arguments[-3:] != ["--json", "--progress", "jsonl"]:
            raise ValueError("desktop audition requires the machine output suffix")
        if len(arguments) < 4 or arguments[2].startswith("--"):
            raise ValueError("desktop audition requires one source image")
        if not Path(arguments[2]).is_absolute():
            raise ValueError("desktop audition source must be an absolute path")

        values: dict[str, list[str]] = {}
        flags: set[str] = set()
        index = 3
        while index < len(arguments):
            option = arguments[index]
            if option == "--json":
                if option in flags:
                    raise ValueError("desktop audition options must not be repeated")
                flags.add(option)
                index += 1
                continue
            if option not in _AUDITION_VALUE_OPTIONS:
                raise ValueError(f"desktop audition option is not allowlisted: {option}")
            if index + 1 >= len(arguments) or arguments[index + 1].startswith("--"):
                raise ValueError(f"desktop audition option requires a value: {option}")
            if option != "--candidate" and option in values:
                raise ValueError("desktop audition options must not be repeated")
            values.setdefault(option, []).append(arguments[index + 1])
            flags.add(option)
            index += 2

        missing = sorted(_AUDITION_REQUIRED_OPTIONS - flags)
        if missing:
            raise ValueError(f"desktop audition options are missing: {', '.join(missing)}")
        if values["--progress"] != ["jsonl"]:
            raise ValueError("desktop audition progress must use JSONL")
        if values["--scale"] not in (["2"], ["4"]):
            raise ValueError("desktop audition scale must be 2 or 4")
        if not Path(values["--cache-root"][0]).is_absolute():
            raise ValueError("desktop audition cache root must be an absolute path")

        try:
            roi_values = [int(value) for value in values["--roi"][0].split(",")]
        except ValueError as error:
            raise ValueError("desktop audition ROI must contain integers") from error
        if len(roi_values) != 4:
            raise ValueError("desktop audition ROI must contain X,Y,WIDTH,HEIGHT")
        rectangle = PixelRect(
            x=roi_values[0],
            y=roi_values[1],
            width=roi_values[2],
            height=roi_values[3],
        )
        if not (
            MIN_AUDITION_ROI_EDGE <= rectangle.width <= MAX_AUDITION_ROI_EDGE
            and MIN_AUDITION_ROI_EDGE <= rectangle.height <= MAX_AUDITION_ROI_EDGE
        ):
            raise ValueError("desktop audition ROI edges must be between 32 and 1024 pixels")
        if "--context-pixels" in values:
            try:
                context_pixels = int(values["--context-pixels"][0])
            except ValueError as error:
                raise ValueError("desktop audition context must be an integer") from error
            if not 16 <= context_pixels <= 128:
                raise ValueError("desktop audition context must be between 16 and 128 pixels")

        candidate_values = values["--candidate"]
        if not 2 <= len(candidate_values) <= 4:
            raise ValueError("desktop audition requires between 2 and 4 candidates")
        candidates = [
            AuditionExecutionCandidate.model_validate_json(value) for value in candidate_values
        ]
        if [candidate.candidate_id for candidate in candidates] != [
            f"candidate-{index}" for index in range(1, len(candidates) + 1)
        ]:
            raise ValueError("desktop audition candidate identifiers must be ordered")
        for candidate in candidates:
            if candidate.model_id not in {"lanczos", "mflux-seedvr2-3b"}:
                raise ValueError("desktop audition model is not allowlisted")
            if candidate.device not in {"cpu", "mlx"}:
                raise ValueError("desktop audition device is not allowlisted")
            if candidate.dtype not in {"uint8", "fp16", "fp16-q8"}:
                raise ValueError("desktop audition dtype is not allowlisted")
            if candidate.model_path is not None and not candidate.model_path.is_absolute():
                raise ValueError("desktop audition model path must be absolute")
        self._validate_environment_contract()
        return self

    def _validate_model_fetch_contract(self) -> DesktopExecutionRequest:
        if self.environment:
            raise ValueError("desktop model fetch environment must be empty")
        arguments = self.arguments
        if arguments[:2] != ["models", "fetch-asset"]:
            raise ValueError("desktop model fetch arguments are not allowlisted")
        if arguments[-3:] != ["--json", "--progress", "jsonl"]:
            raise ValueError("desktop model fetch arguments require the machine output suffix")
        middle = arguments[2:-3]
        if len(middle) not in {4, 5}:
            raise ValueError("desktop model fetch arguments are not allowlisted")
        model_id, asset_id, license_option, accepted_license, *flags = middle
        if license_option != "--accept-license" or flags not in ([], ["--force"]):
            raise ValueError("desktop model fetch arguments are not allowlisted")
        allowed_assets = {
            ("mflux-seedvr2-3b", "seedvr2-transformer"),
            ("mflux-seedvr2-3b", "seedvr2-vae"),
        }
        if (model_id, asset_id) not in allowed_assets:
            raise ValueError("desktop model fetch asset is not allowlisted")
        if accepted_license != "Apache-2.0":
            raise ValueError("desktop model fetch licence is not allowlisted")
        return self


class DesktopExecutionResponse(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    operation_id: DesktopOperationId
    status: Literal["completed"] = "completed"
    exit_code: int = Field(ge=-255, le=255)
    stdout: str
    stderr: str = Field(max_length=MAX_DESKTOP_EXECUTION_STDERR_BYTES)


class DesktopControllerHello(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["hello"] = "hello"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    process_id: int = Field(gt=0)
    core_version: str = Field(min_length=1, max_length=80)
    capabilities: list[DesktopControllerCapability]
    max_request_bytes: int = Field(gt=0, le=MAX_DESKTOP_CONTROLLER_LINE_BYTES)
    max_execution_request_bytes: int = Field(gt=0, le=MAX_DESKTOP_EXECUTION_REQUEST_BYTES)
    max_execution_response_bytes: int = Field(gt=0, le=MAX_DESKTOP_EXECUTION_RESPONSE_BYTES)


class _ControllerEventBase(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    request_id: DesktopRequestId


class DesktopControllerPong(_ControllerEventBase):
    event: Literal["pong"] = "pong"


class DesktopControllerAccepted(_ControllerEventBase):
    event: Literal["accepted"] = "accepted"
    operation_id: DesktopOperationId
    process_id: int = Field(gt=0)


DesktopMachineProgress: TypeAlias = Annotated[
    StartedEvent | ProgressEvent,
    Field(discriminator="event"),
]


class DesktopControllerProgress(_ControllerEventBase):
    event: Literal["progress"] = "progress"
    operation_id: DesktopOperationId
    progress: DesktopMachineProgress


class DesktopControllerSignalled(_ControllerEventBase):
    event: Literal["signalled"] = "signalled"
    operation_id: DesktopOperationId
    signal: Literal["pause", "cancel"]


class DesktopControllerCompleted(_ControllerEventBase):
    event: Literal["completed"] = "completed"
    operation_id: DesktopOperationId
    exit_code: int = Field(ge=-255, le=255)


class DesktopControllerStopped(_ControllerEventBase):
    event: Literal["stopped"] = "stopped"


class DesktopControllerError(StrictModel):
    schema_version: Literal[1] = DESKTOP_CONTROLLER_SCHEMA_VERSION
    protocol: Literal["raster-upscale-desktop-controller"] = DESKTOP_CONTROLLER_PROTOCOL
    event: Literal["error"] = "error"
    controller_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    request_id: DesktopRequestId | None = None
    operation_id: DesktopOperationId | None = None
    code: Literal[
        "controller.invalid-command",
        "controller.request-too-large",
        "controller.execution-busy",
        "controller.execution-request-invalid",
        "controller.execution-spawn-failed",
        "controller.execution-response-failed",
    ]
    retryable: bool = False


DesktopControllerEvent: TypeAlias = Annotated[
    DesktopControllerHello
    | DesktopControllerPong
    | DesktopControllerAccepted
    | DesktopControllerProgress
    | DesktopControllerSignalled
    | DesktopControllerCompleted
    | DesktopControllerStopped
    | DesktopControllerError,
    Field(discriminator="event"),
]
DESKTOP_CONTROLLER_EVENT_ADAPTER: TypeAdapter[DesktopControllerEvent] = TypeAdapter(
    DesktopControllerEvent
)


def encode_desktop_controller_message(message: BaseModel) -> str:
    return json.dumps(
        message.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def decode_desktop_controller_command(raw: str) -> DesktopControllerCommand:
    if len(raw.encode("utf-8")) > MAX_DESKTOP_CONTROLLER_LINE_BYTES:
        raise ValueError("desktop controller request exceeds its byte limit")
    return DESKTOP_CONTROLLER_COMMAND_ADAPTER.validate_json(raw)
