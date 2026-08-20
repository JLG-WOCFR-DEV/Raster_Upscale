from __future__ import annotations

from pathlib import Path


def test_realesrgan_control_script_is_explicit_and_fail_closed() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (root / "scripts" / "rtx" / "realesrgan-control.ps1").read_text(
        encoding="utf-8"
    )

    terms = "BSD-3-Clause-claimed-by-converter-review-required"
    assert "[switch]$FetchWeights" in script
    assert '[string]$AcceptedWeightTerms = ""' in script
    assert f'$RequiredWeightTerms = "{terms}"' in script
    assert "if ($FetchWeights)" in script
    assert "models fetch $ModelId --accept-license $AcceptedWeightTerms" in script
    assert "doctor --json --require-cuda" in script
    assert '"realesrgan-x4plus-control"' in script
    assert '"technical-seams", "technical-alpha"' in script
    assert '"tile_size=0"' in script
    assert '"tile_size=96"' in script
    assert '"--dtype", "fp16"' in script
    assert "bundle create" in script
    assert "bundle verify $BundlePath" in script
    assert '"realesrgan-control-$($Lane.Name).zip"' in script
    assert "--privacy structured" in script
    assert "Set-Content" not in script
    assert "not-an-s10-pareto" in script
