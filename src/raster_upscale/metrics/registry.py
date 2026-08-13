from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from importlib.resources import files
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MetricAxis(StrEnum):
    FIDELITY = "fidelity"
    PERCEPTION = "perception"
    TASK = "task"
    RISK = "risk"
    COST = "cost"


class MetricDirection(StrEnum):
    LOWER = "lower"
    HIGHER = "higher"
    TARGET = "target"


class CalibrationStatus(StrEnum):
    UNCALIBRATED = "uncalibrated"
    DESCRIPTIVE = "descriptive"
    HUMAN_CALIBRATED = "human-calibrated"


class MetricDefinition(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1)
    axis: MetricAxis
    unit: str = Field(min_length=1)
    direction: MetricDirection
    domains: list[str] = Field(min_length=1)
    calibration: CalibrationStatus
    protocol: str = Field(min_length=1)
    display_digits: int = Field(default=4, ge=0, le=8)
    target_value: float | None = None

    @model_validator(mode="after")
    def validate_target(self) -> MetricDefinition:
        if self.direction is MetricDirection.TARGET and self.target_value is None:
            raise ValueError("target direction requires target_value")
        if self.direction is not MetricDirection.TARGET and self.target_value is not None:
            raise ValueError("target_value is only valid for target direction")
        return self

    @property
    def display_label(self) -> str:
        if self.direction is MetricDirection.LOWER:
            arrow = "↓"
        elif self.direction is MetricDirection.HIGHER:
            arrow = "↑"
        else:
            assert self.target_value is not None
            arrow = f"↔{self.target_value:g}"
        return f"{self.label} {arrow}"


class ProfileMetric(StrictModel):
    metric_id: str
    primary: bool = False
    required: bool = False
    pareto: bool = True
    display: bool = True


class CompositeComponent(StrictModel):
    metric_id: str
    weight: float = Field(gt=0)
    scale: float = 1.0
    offset: float = 0.0
    clamp_min: float = 0.0
    clamp_max: float | None = None

    @model_validator(mode="after")
    def validate_clamp(self) -> CompositeComponent:
        if self.scale == 0:
            raise ValueError("composite scale must be non-zero")
        if self.clamp_max is not None and self.clamp_max < self.clamp_min:
            raise ValueError("clamp_max must be >= clamp_min")
        return self


class CompositeDefinition(StrictModel):
    output_metric: str
    components: list[CompositeComponent] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_weights(self) -> CompositeDefinition:
        total = sum(component.weight for component in self.components)
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"composite weights must sum to 1.0, got {total}")
        return self


class BenchmarkProfile(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*-v[1-9][0-9]*$")
    title: str = Field(min_length=1)
    domains: list[str] = Field(min_length=1)
    judges: list[str] = Field(default_factory=list)
    strata: list[str] = Field(default_factory=list)
    metrics: list[ProfileMetric] = Field(min_length=1)
    composite: CompositeDefinition | None = None
    research_only: bool = False
    omitted_components: list[str] = Field(default_factory=list)


class MetricCatalog(StrictModel):
    schema_version: Literal[1] = 1
    metrics: list[MetricDefinition] = Field(min_length=1)
    profiles: list[BenchmarkProfile] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_references(self) -> MetricCatalog:
        metric_ids = [metric.id for metric in self.metrics]
        if len(metric_ids) != len(set(metric_ids)):
            raise ValueError("metric ids must be unique")
        profile_ids = [profile.id for profile in self.profiles]
        if len(profile_ids) != len(set(profile_ids)):
            raise ValueError("profile ids must be unique")
        judges = [judge for profile in self.profiles for judge in profile.judges]
        if len(judges) != len(set(judges)):
            raise ValueError("judge ids must map to only one profile")
        known = set(metric_ids)
        for profile in self.profiles:
            profile_metrics = [item.metric_id for item in profile.metrics]
            if len(profile_metrics) != len(set(profile_metrics)):
                raise ValueError(f"profile {profile.id!r} repeats a metric")
            missing = set(profile_metrics) - known
            if missing:
                raise ValueError(f"profile {profile.id!r} references unknown metrics: {missing}")
            primary = [item.metric_id for item in profile.metrics if item.primary]
            if len(primary) != 1:
                raise ValueError(
                    f"profile {profile.id!r} must declare exactly one primary metric"
                )
            if profile.composite is not None:
                component_ids = {component.metric_id for component in profile.composite.components}
                required = component_ids | {profile.composite.output_metric}
                if not required <= set(profile_metrics):
                    raise ValueError(
                        f"profile {profile.id!r} composite metrics must belong to the profile"
                    )
        return self


class MetricRegistry:
    def __init__(self, catalog: MetricCatalog) -> None:
        self.catalog = catalog
        self._metrics = {metric.id: metric for metric in catalog.metrics}
        self._profiles = {profile.id: profile for profile in catalog.profiles}
        self._judge_profiles = {
            judge: profile for profile in catalog.profiles for judge in profile.judges
        }

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> MetricRegistry:
        return cls(MetricCatalog.model_validate(payload))

    def metric(self, metric_id: str) -> MetricDefinition:
        try:
            return self._metrics[metric_id]
        except KeyError as exc:
            raise KeyError(f"unknown metric {metric_id!r}") from exc

    def profile(self, profile_id: str) -> BenchmarkProfile:
        try:
            return self._profiles[profile_id]
        except KeyError as exc:
            raise KeyError(f"unknown benchmark profile {profile_id!r}") from exc

    def profile_for_judge(self, judge: str) -> BenchmarkProfile | None:
        return self._judge_profiles.get(judge)

    def primary_metric(self, profile: BenchmarkProfile) -> MetricDefinition:
        item = next(item for item in profile.metrics if item.primary)
        return self.metric(item.metric_id)

    def observed_metadata(self, metric_ids: list[str]) -> dict[str, Any]:
        known = sorted(set(metric_ids) & set(self._metrics))
        unknown = sorted(set(metric_ids) - set(self._metrics))
        from raster_upscale.metrics.evaluators import default_evaluator_registry

        return {
            "definitions": [self.metric(metric_id).model_dump(mode="json") for metric_id in known],
            "unregistered": unknown,
            "evaluators": default_evaluator_registry().metadata_for_metrics(known),
        }

    def profile_metadata(self, profile: BenchmarkProfile) -> dict[str, Any]:
        from raster_upscale.metrics.evaluators import default_evaluator_registry

        metric_ids = [item.metric_id for item in profile.metrics]
        return {
            "schema_version": self.catalog.schema_version,
            "profile": profile.model_dump(mode="json"),
            "metrics": [
                self.metric(item.metric_id).model_dump(mode="json") for item in profile.metrics
            ],
            "evaluators": default_evaluator_registry().metadata_for_metrics(metric_ids),
        }


@lru_cache(maxsize=1)
def default_metric_registry() -> MetricRegistry:
    from raster_upscale.metrics.evaluators import default_evaluator_registry

    resource = files("raster_upscale.metrics.builtin").joinpath("registry-v1.yaml")
    payload = yaml.safe_load(resource.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("built-in metric registry must contain a mapping")
    registry = MetricRegistry.from_mapping(payload)
    default_evaluator_registry().validate_metric_catalog(
        {metric.id for metric in registry.catalog.metrics},
        {metric.protocol for metric in registry.catalog.metrics},
    )
    return registry
