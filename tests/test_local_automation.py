from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_github_automation_is_retired() -> None:
    workflows = ROOT / ".github" / "workflows"
    assert not list(workflows.glob("*.yml"))
    assert not (ROOT / ".github" / "dependabot.yml").exists()


def test_local_check_keeps_source_gates_and_macos_skip_explicit() -> None:
    script = (ROOT / "scripts" / "check-local.sh").read_text(encoding="utf-8")

    assert "pip check" in script
    assert "ruff check" in script
    assert "mypy" in script
    assert "generate_cli_reference.py --check" in script
    assert "generate_cli_help_snapshots.py --check" in script
    assert "export_json_schemas.py --check" in script
    assert "generate_roadmap_state.py --check" in script
    assert 'npm --prefix "$APP_ROOT" run check' in script
    assert 'cargo check --locked --manifest-path "$APP_ROOT/src-tauri/Cargo.toml"' in script
    assert 'cargo test --locked --manifest-path "$APP_ROOT/src-tauri/Cargo.toml"' in script
    assert "--cov-fail-under=67" in script
    assert '"$(uname -s)" == "Darwin"' in script
    assert (
        "test_source_tree_rejects_portable_casefold_and_unicode_collisions" in script
    )
    assert "lab_scoreboard.py" in script


def test_local_release_fails_closed_before_building() -> None:
    script = (ROOT / "scripts" / "release-local.sh").read_text(encoding="utf-8")
    clean_gate = script.index("git status --porcelain")
    source_gate = script.index("check-local.sh")
    identity = script.index("scripts/release/prepare.py --tag")
    build = script.index("-m build --outdir")
    install_smoke = script.index("pip install --no-deps --target")
    manifest = script.index("scripts/release/prepare.py", build)
    checksums = script.index("shasum -a 256 -c SHA256SUMS")

    assert clean_gate < source_gate < identity < build < install_smoke < manifest < checksums
    assert "gh release" not in script
    assert "git push" not in script
