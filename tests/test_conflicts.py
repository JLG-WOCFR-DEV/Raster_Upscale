from pathlib import Path

import pytest

from raster_upscale.conflicts import (
    ConflictAction,
    ConflictError,
    ConflictPolicy,
    normalize_conflict_policy,
    resolve_destination,
)


def test_conflict_policies_fail_skip_overwrite_and_rename(tmp_path: Path) -> None:
    destination = tmp_path / "evidence.tar.zip"
    destination.write_text("existing", encoding="utf-8")
    (tmp_path / "evidence-2.tar.zip").write_text("also existing", encoding="utf-8")

    with pytest.raises(ConflictError, match="already exists"):
        resolve_destination(destination, policy=ConflictPolicy.FAIL)
    assert resolve_destination(destination, policy=ConflictPolicy.SKIP).skipped is True
    assert resolve_destination(destination, policy=ConflictPolicy.OVERWRITE).overwrites is True
    renamed = resolve_destination(destination, policy=ConflictPolicy.RENAME)
    assert renamed.action is ConflictAction.RENAME
    assert renamed.destination == tmp_path / "evidence-3.tar.zip"
    assert not renamed.destination.exists()


def test_legacy_overwrite_cannot_contradict_explicit_policy() -> None:
    assert normalize_conflict_policy(
        ConflictPolicy.FAIL, legacy_overwrite=True
    ) is ConflictPolicy.OVERWRITE
    with pytest.raises(ConflictError, match="cannot be combined"):
        normalize_conflict_policy(ConflictPolicy.RENAME, legacy_overwrite=True)
