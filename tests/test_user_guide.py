from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "GUIDE_UTILISATEUR.md"


def test_user_guide_exists_and_is_linked() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    index = (ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    app_readme = (ROOT / "app" / "README.md").read_text(encoding="utf-8")
    assert "GUIDE_UTILISATEUR.md" in index
    assert "docs/GUIDE_UTILISATEUR.md" in readme
    assert "../docs/GUIDE_UTILISATEUR.md" in app_readme
    assert "CLI_REFERENCE.md" in text


def test_user_guide_keeps_results_proofs_previews_and_weights_distinct() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    for marker in ("**Résultat**", "**Preuve**", "**Aperçu**", "**Poids**"):
        assert marker in text
    assert "Ne supprime pas `.raster-upscale-evidence`" in text
    assert "pour « réparer »" in text
    assert "Oublier n’enlève que le raccourci" in text
    assert "comparison-previews-v1" in text
    assert "dev.wocfr.raster-upscale-evidence" in text


def test_user_guide_does_not_give_stale_or_commercial_advice() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    folded = text.casefold()
    assert "meilleur que topaz" in folded
    assert "pas de claim" in folded
    assert "refusée à la relecture" not in folded
    assert "ß.png" not in text
    assert "le transport ipc actuel casse" not in folded
    assert "n’est pas encore l’ordre d’exécution" not in folded
    assert "Relocaliser" in text
    assert "Télécharger et vérifier" in text
    assert "Retirer les assets locaux" in text
    assert "JPEG refuse une source avec canal alpha" in text
    assert "moteur par image" in folded
