from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelStatus(StrEnum):
    READY = "ready"
    EXPERIMENTAL = "experimental"
    PLANNED = "planned"
    BLOCKED = "blocked"


class AdapterKind(StrEnum):
    LANCZOS = "lanczos"
    SPANDREL = "spandrel"
    EXTERNAL = "external"


class ModelAssetRole(StrEnum):
    CHECKPOINT = "checkpoint"
    BASE_MODEL = "base-model"
    VAE = "vae"
    TOKENIZER = "tokenizer"
    CODE = "code"
    OTHER = "other"


class ImplementationSpec(StrictModel):
    repository: str | None = None
    revision: str | None = None
    code_license: str
    python: str | None = None
    trust_remote_code: Literal[False] = False


class ArtifactSpec(StrictModel):
    source: str
    revision: str | None = None
    sha256: str | None = None
    filename: str | None = None
    size_bytes: int | None = Field(default=None, ge=1)
    license: str
    license_url: str | None = None
    attribution: str | None = None
    redistributable: bool | None = None
    commercial_use: bool | None = None
    required: bool = True
    serialization: Literal["safetensors", "pickle", "directory", "other"] | None = None


class ModelAssetSpec(ArtifactSpec):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    role: ModelAssetRole


class TilingCapabilities(StrictModel):
    pixel: bool = False
    latent: bool = False
    vae: bool = False


class CapabilitiesSpec(StrictModel):
    scales: list[float] = Field(default_factory=list)
    arbitrary_target_size: bool = False
    devices: list[str] = Field(default_factory=list)
    dtypes: list[str] = Field(default_factory=list)
    deterministic_seed: bool = False
    alpha: Literal["native", "passthrough", "unsupported"] = "unsupported"
    tiling: TilingCapabilities = Field(default_factory=TilingCapabilities)


class ParameterSpec(StrictModel):
    type: Literal["integer", "number", "boolean", "string", "enum"]
    default: Any = None
    minimum: float | None = None
    maximum: float | None = None
    choices: list[Any] | None = None
    description: str | None = None

    @model_validator(mode="after")
    def validate_enum_choices(self) -> ParameterSpec:
        if self.type == "enum" and not self.choices:
            raise ValueError("enum parameters require non-empty choices")
        if self.type not in {"integer", "number"} and (
            self.minimum is not None or self.maximum is not None
        ):
            raise ValueError("minimum/maximum are only valid for integer and number parameters")
        return self


EnvironmentVariableName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]


class ExternalWorkerSpec(StrictModel):
    protocol_version: Literal[1, 2] = 1
    mode: Literal["one-shot", "persistent"] = "one-shot"
    command: list[str] | None = None
    environment: str | None = None
    timeout_seconds: int = Field(default=3600, ge=1)
    startup_timeout_seconds: int = Field(default=900, ge=1)
    shutdown_timeout_seconds: int = Field(default=30, ge=1)
    max_stdout_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    max_stderr_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    working_directory: str | None = None
    environment_passthrough: list[EnvironmentVariableName] = Field(default_factory=list)
    environment_variables: dict[EnvironmentVariableName, str] = Field(default_factory=dict)
    network_access: Literal["allow", "deny"] = "allow"

    @model_validator(mode="after")
    def validate_transport(self) -> ExternalWorkerSpec:
        if self.mode == "persistent" and self.protocol_version != 2:
            raise ValueError("persistent workers require protocol_version 2")
        if self.mode == "one-shot" and self.protocol_version != 1:
            raise ValueError("one-shot workers currently require protocol_version 1")
        return self


class ModelManifest(StrictModel):
    schema_version: Literal[1]
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    display_name: str
    family: str
    task: str = "image-super-resolution"
    status: ModelStatus
    adapter: AdapterKind
    implementation: ImplementationSpec
    checkpoint: ArtifactSpec | None = None
    base_models: list[ArtifactSpec] = Field(default_factory=list)
    assets: list[ModelAssetSpec] = Field(default_factory=list)
    capabilities: CapabilitiesSpec
    parameters: dict[str, ParameterSpec] = Field(default_factory=dict)
    external_worker: ExternalWorkerSpec | None = None
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_adapter_configuration(self) -> ModelManifest:
        if self.adapter == AdapterKind.EXTERNAL and self.external_worker is None:
            raise ValueError("external adapters require external_worker configuration")
        pickle_assets = [
            artifact
            for artifact in ([self.checkpoint] if self.checkpoint else []) + self.assets
            if artifact.serialization == "pickle"
        ]
        if pickle_assets:
            if self.adapter != AdapterKind.EXTERNAL or self.external_worker is None:
                raise ValueError("pickle checkpoints require an external worker")
            if self.external_worker.network_access != "deny":
                raise ValueError("pickle checkpoints require network_access: deny")
        asset_ids = [asset.id for asset in self.assets]
        if len(asset_ids) != len(set(asset_ids)):
            raise ValueError("model asset ids must be unique")
        return self
