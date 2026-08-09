from __future__ import annotations

import re
from pathlib import Path

import yaml

_PINNED_ACTION = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")


def test_every_github_action_is_pinned_to_a_full_commit() -> None:
    workflows = Path(__file__).parents[1] / ".github" / "workflows"
    actions: list[str] = []
    for path in workflows.glob("*.yml"):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job in payload["jobs"].values():
            for step in job.get("steps", []):
                if "uses" in step:
                    actions.append(str(step["uses"]))
    assert actions
    assert all(_PINNED_ACTION.fullmatch(action) for action in actions), actions


def test_release_workflow_fails_closed_before_creating_a_release() -> None:
    workflow = (
        Path(__file__).parents[1] / ".github" / "workflows" / "release.yml"
    ).read_text(encoding="utf-8")
    vacancy = workflow.index("gh release view")
    source_gate = workflow.index("pytest -ra")
    build = workflow.index("python -m build --outdir dist")
    manifest = workflow.index("scripts/release/prepare.py", build)
    publication = workflow.index("gh release create")

    assert vacancy < source_gate < build < manifest < publication
    assert "--verify-tag" in workflow
    assert "actions/attest-build-provenance@" in workflow
