from __future__ import annotations

import sys
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

if sys.version_info >= (3, 11):  # noqa: UP036 - isolated workers may still use Python 3.10
    from enum import StrEnum
else:  # Python 3.10 worker environments
    from enum import Enum

    class StrEnum(str, Enum):  # noqa: UP042 - worker envs may still use Python 3.10
        pass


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


class ModelDomain(StrEnum):
    GENERAL = "general"
    PHOTO = "photo"
    PORTRAIT = "portrait"
    DOCUMENT_TEXT = "document-text"
    ILLUSTRATION_SCREEN = "illustration-screen"
    ARCHIVE = "archive"
    PROTOCOL_FIXTURE = "protocol-fixture"


class RuntimeExecution(StrEnum):
    IN_PROCESS = "in-process"
    EXTERNAL_ONE_SHOT = "external-one-shot"
    EXTERNAL_PERSISTENT = "external-persistent"


class RuntimeContractStatus(StrEnum):
    DECLARED = "declared"
    LEGACY_UNVERIFIED = "legacy-unverified"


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


class ChannelContractSpec(StrictModel):
    input: list[Literal["gray", "rgb", "rgba"]] = Field(default_factory=lambda: ["rgb"])
    output: list[Literal["gray", "rgb", "rgba"]] = Field(default_factory=lambda: ["rgb"])
    alpha: Literal["native", "passthrough", "unsupported"] = "unsupported"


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


class ModelContractSpec(StrictModel):
    family: str
    task: str = "image-super-resolution"
    domains: list[ModelDomain] = Field(min_length=1)
    native_scales: list[float] = Field(default_factory=list)
    arbitrary_target_size: bool = False
    channels: ChannelContractSpec = Field(default_factory=ChannelContractSpec)
    deterministic_seed: bool = False
    tiling: TilingCapabilities = Field(default_factory=TilingCapabilities)
    controls: dict[str, ParameterSpec] = Field(default_factory=dict)
    implementation: ImplementationSpec
    checkpoint: ArtifactSpec | None = None
    base_models: list[ArtifactSpec] = Field(default_factory=list)
    assets: list[ModelAssetSpec] = Field(default_factory=list)


class RuntimeProviderSpec(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    device: str
    dtypes: list[str] = Field(min_length=1)


class RuntimeConversionSpec(StrictModel):
    mode: Literal["none", "load-time", "precompiled"] = "none"
    format: str | None = None
    cacheable: bool = False


class RuntimeCacheSpec(StrictModel):
    mode: Literal["none", "memory", "filesystem", "hybrid"] = "none"
    scope: Literal["request", "session", "global"] = "request"
    key_fields: list[str] = Field(default_factory=list)


class RuntimeContractSpec(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    framework: str
    adapter: AdapterKind
    execution: RuntimeExecution
    providers: list[RuntimeProviderSpec] = Field(min_length=1)
    conversion: RuntimeConversionSpec = Field(default_factory=RuntimeConversionSpec)
    cache: RuntimeCacheSpec = Field(default_factory=RuntimeCacheSpec)
    external_worker: ExternalWorkerSpec | None = None
    contract_status: RuntimeContractStatus = RuntimeContractStatus.DECLARED

    @model_validator(mode="after")
    def validate_runtime(self) -> RuntimeContractSpec:
        provider_ids = [provider.id for provider in self.providers]
        if len(provider_ids) != len(set(provider_ids)):
            raise ValueError("runtime provider ids must be unique")
        external = self.execution in {
            RuntimeExecution.EXTERNAL_ONE_SHOT,
            RuntimeExecution.EXTERNAL_PERSISTENT,
        }
        if external != (self.adapter == AdapterKind.EXTERNAL):
            raise ValueError("external execution and adapter declarations must agree")
        if external and self.external_worker is None:
            raise ValueError("external runtimes require external_worker configuration")
        if not external and self.external_worker is not None:
            raise ValueError("in-process runtimes cannot declare an external worker")
        if self.external_worker is not None:
            expected = (
                RuntimeExecution.EXTERNAL_PERSISTENT
                if self.external_worker.mode == "persistent"
                else RuntimeExecution.EXTERNAL_ONE_SHOT
            )
            if self.execution != expected:
                raise ValueError("runtime execution does not match external worker mode")
        if self.conversion.cacheable and self.cache.mode == "none":
            raise ValueError("cacheable runtime conversion requires a cache declaration")
        return self


class ModelManifest(StrictModel):
    schema_version: Literal[2] = 2
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    display_name: str
    status: ModelStatus
    model: ModelContractSpec
    runtime: RuntimeContractSpec
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_manifest(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 1)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(f"model manifest schema_version must be an integer, got {version!r}")
        if version == 2:
            return value
        if version != 1:
            raise ValueError(f"unsupported model manifest schema_version {version!r}")
        legacy = dict(value)
        capabilities = dict(legacy.get("capabilities") or {})
        adapter = AdapterKind(legacy["adapter"])
        worker = legacy.get("external_worker")
        if adapter == AdapterKind.EXTERNAL:
            worker_mode = (worker or {}).get("mode", "one-shot")
            execution = (
                RuntimeExecution.EXTERNAL_PERSISTENT
                if worker_mode == "persistent"
                else RuntimeExecution.EXTERNAL_ONE_SHOT
            )
        else:
            execution = RuntimeExecution.IN_PROCESS
        family = str(legacy.get("family") or "unknown")
        domains = (
            [ModelDomain.PROTOCOL_FIXTURE]
            if family == "protocol-fixture"
            else [ModelDomain.GENERAL]
        )
        devices = list(capabilities.get("devices") or ["cpu"])
        dtypes = list(capabilities.get("dtypes") or ["auto"])
        runtime_id = f"legacy-{adapter.value}"
        return {
            "schema_version": 2,
            "id": legacy["id"],
            "display_name": legacy["display_name"],
            "status": legacy["status"],
            "model": {
                "family": family,
                "task": legacy.get("task", "image-super-resolution"),
                "domains": domains,
                "native_scales": capabilities.get("scales", []),
                "arbitrary_target_size": capabilities.get(
                    "arbitrary_target_size", False
                ),
                "channels": {
                    "input": ["rgb", "rgba"],
                    "output": ["rgb", "rgba"],
                    "alpha": capabilities.get("alpha", "unsupported"),
                },
                "deterministic_seed": capabilities.get("deterministic_seed", False),
                "tiling": capabilities.get("tiling", {}),
                "controls": legacy.get("parameters", {}),
                "implementation": legacy["implementation"],
                "checkpoint": legacy.get("checkpoint"),
                "base_models": legacy.get("base_models", []),
                "assets": legacy.get("assets", []),
            },
            "runtime": {
                "id": runtime_id,
                "framework": runtime_id,
                "adapter": adapter,
                "execution": execution,
                "providers": [
                    {"id": f"legacy-{device}", "device": device, "dtypes": dtypes}
                    for device in devices
                ],
                "conversion": {"mode": "none", "cacheable": False},
                "cache": {"mode": "none", "scope": "request", "key_fields": []},
                "external_worker": worker,
                "contract_status": RuntimeContractStatus.LEGACY_UNVERIFIED,
            },
            "notes": legacy.get("notes", []),
        }

    @property
    def family(self) -> str:
        return self.model.family

    @property
    def task(self) -> str:
        return self.model.task

    @property
    def adapter(self) -> AdapterKind:
        return self.runtime.adapter

    @property
    def implementation(self) -> ImplementationSpec:
        return self.model.implementation

    @property
    def checkpoint(self) -> ArtifactSpec | None:
        return self.model.checkpoint

    @property
    def base_models(self) -> list[ArtifactSpec]:
        return self.model.base_models

    @property
    def assets(self) -> list[ModelAssetSpec]:
        return self.model.assets

    @property
    def capabilities(self) -> CapabilitiesSpec:
        return CapabilitiesSpec(
            scales=self.model.native_scales,
            arbitrary_target_size=self.model.arbitrary_target_size,
            devices=list(dict.fromkeys(provider.device for provider in self.runtime.providers)),
            dtypes=list(
                dict.fromkeys(
                    dtype
                    for provider in self.runtime.providers
                    for dtype in provider.dtypes
                )
            ),
            deterministic_seed=self.model.deterministic_seed,
            alpha=self.model.channels.alpha,
            tiling=self.model.tiling,
        )

    @property
    def parameters(self) -> dict[str, ParameterSpec]:
        return self.model.controls

    @property
    def external_worker(self) -> ExternalWorkerSpec | None:
        return self.runtime.external_worker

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
