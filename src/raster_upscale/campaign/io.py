"""Load and validate campaign YAML/JSON manifests."""

from __future__ import annotations

from pathlib import Path

import yaml

from raster_upscale.campaign.schema import CampaignManifest


class CampaignError(ValueError):
    """Invalid campaign manifest or configuration."""


def load_campaign(path: Path) -> CampaignManifest:
    path = path.resolve()
    if not path.is_file():
        raise CampaignError(f"Campaign manifest not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        if path.suffix.lower() in {".yaml", ".yml"}:
            data = yaml.safe_load(text)
        else:
            import json

            data = json.loads(text)
    except Exception as exc:
        raise CampaignError(f"Failed to parse {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CampaignError("Campaign manifest root must be a mapping")
    try:
        return CampaignManifest.model_validate(data)
    except Exception as exc:
        raise CampaignError(f"Invalid campaign schema in {path}: {exc}") from exc


def resolve_campaign_path(campaign_path: Path, relative: str) -> Path:
    """Resolve a path relative to the campaign file's directory, then cwd."""
    if not relative:
        raise CampaignError("Empty path in campaign")
    candidate = Path(relative)
    if candidate.is_absolute():
        return candidate
    from_campaign = (campaign_path.parent / relative).resolve()
    if from_campaign.exists():
        return from_campaign
    from_cwd = Path.cwd() / relative
    return from_cwd.resolve()
