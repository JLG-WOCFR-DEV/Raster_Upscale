"""Build a portable NVIDIA / Windows RTX test pack.

Produces a folder (and optional ZIP) you can copy to a machine with a CUDA GPU.
Primary entry points: ``RUN_ME.ps1`` and ``START.html`` (big “Export / Test NVIDIA” UX).
"""

from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from raster_upscale import __version__
from raster_upscale.conflicts import ConflictPolicy, resolve_destination

_REPO_FILES = (
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "STATUS.md",
    "ROADMAP.md",
)

_REPO_TREES = (
    "src/raster_upscale",
    "scripts/rtx",
    "scripts/pisasr",
    "scripts/bootstrap.ps1",
    "scripts/bootstrap.sh",
    "docs/hardware-smokes.md",
    "docs/pisasr-setup.md",
    "docs/engine-selection.md",
    "docs/nvidia-export.md",
    "docs/rtx-4080-day.md",
    "docs/evidence-bundles.md",
    "docs/worker-protocol.md",
    "docs/document-gate-v1.md",
    "campaigns/nvidia-smoke-v1.yaml",
)

_OPTIONAL_TREES = (
    "corpus/smoke-v0.2",
    "evaluations/campaigns/real-scans-rollup",
    "dist",
)


def _copy_path(src: Path, dst: Path) -> None:
    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(
            src,
            dst,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc",
                ".DS_Store",
                "*.egg-info",
            ),
        )
    elif src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run_me_ps1() -> str:
    return r"""# Raster_Upscale — one-click NVIDIA smoke (Windows + CUDA)
# Double-click or:  powershell -ExecutionPolicy Bypass -File .\RUN_ME.ps1
param(
    [switch]$SkipDownload,
    [switch]$SkipPiSA,
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

function Invoke-Native {
    param(
        [string]$Executable,
        [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
    )
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable $($Arguments -join ' ') failed with exit code $LASTEXITCODE."
    }
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Raster_Upscale · NVIDIA export pack" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Project: $Root"
Write-Host ""

if (-not $Python) {
    $venvPy = Join-Path $Root ".venv\Scripts\python.exe"
    if (Test-Path $venvPy) { $Python = $venvPy }
    else { $Python = "python" }
}

# 1) Bootstrap core env if needed
if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    Write-Host "[1/6] Creating .venv + installing package (dev,spandrel)..." -ForegroundColor Yellow
    Invoke-Native python -m venv .venv
    $Python = Join-Path $Root ".venv\Scripts\python.exe"
    Invoke-Native $Python -m pip install --upgrade pip
    Invoke-Native $Python -m pip install -e ".[dev,spandrel]"
} else {
    $Python = Join-Path $Root ".venv\Scripts\python.exe"
    Write-Host "[1/6] Reusing .venv" -ForegroundColor Green
}

# 2) Doctor (must see CUDA)
Write-Host "[2/6] CUDA preflight..." -ForegroundColor Yellow
& $Python -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 2)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "       CPU-only PyTorch detected; installing the official CUDA wheel..." -ForegroundColor Yellow
    $cudaInstaller = Join-Path $Root "scripts\rtx\install-pytorch-cuda.ps1"
    & $cudaInstaller -ProjectRoot $Root -Python $Python
}
$DoctorJson = & $Python -m raster_upscale doctor --json --require-cuda
$DoctorExitCode = $LASTEXITCODE
$DoctorJson | Out-File -Encoding utf8 "doctor-nvidia.json"
if ($DoctorExitCode -ne 0) { throw "CUDA preflight failed. See doctor-nvidia.json." }
Write-Host "       Wrote doctor-nvidia.json"

# 3) Smoke corpus
$Corpus = Join-Path $Root "corpus\smoke-v0.2\corpus.json"
if (-not (Test-Path $Corpus)) {
    Write-Host "[3/6] Generating smoke corpus..." -ForegroundColor Yellow
    & $Python -m raster_upscale corpus generate-smoke --output (Join-Path $Root "corpus\smoke-v0.2")
} else {
    Write-Host "[3/6] Smoke corpus present" -ForegroundColor Green
}

# 4) Real-PLKSR smoke (full + tiled)
Write-Host "[4/6] Real-PLKSR full-frame + tiled smoke..." -ForegroundColor Yellow
$rtx = Join-Path $Root "scripts\rtx\realplksr-smoke.ps1"
if ($SkipDownload) {
    & $rtx -ProjectRoot $Root -Python $Python -SkipDownload
} else {
    & $rtx -ProjectRoot $Root -Python $Python
}

# 5) Optional PiSA (only if env already configured)
if (-not $SkipPiSA) {
    Write-Host "[5/6] PiSA-SR smoke (skipped if RASTER_UPSCALE_PISASR_* unset)..." -ForegroundColor Yellow
    $pisa = Join-Path $Root "scripts\pisasr\run-smoke.ps1"
    if (Test-Path $pisa) {
        try {
            & $pisa
        } catch {
            Write-Host "       PiSA skipped/failed: $_" -ForegroundColor DarkYellow
            Write-Host "       See docs\pisasr-setup.md"
        }
    }
} else {
    Write-Host "[5/6] PiSA skipped (-SkipPiSA)" -ForegroundColor DarkYellow
}

# 6) Next steps
Write-Host "[6/6] Done." -ForegroundColor Green
Write-Host ""
Write-Host "Next:" -ForegroundColor Cyan
Write-Host "  - Open evaluations\realplksr-full-vs-tiled\index.html (blind votes)"
Write-Host "  - Verify:  python -m raster_upscale bundle verify evidence\realplksr-smoke\*.zip"
Write-Host "  - Preferred 4080 paths: scripts\rtx\rtx-4080-day.ps1"
Write-Host "  - Copy evidence\*.zip + doctor-rtx-4080.json (or doctor-nvidia.json) back to the Mac lab"
Write-Host "  - Mac rankings context: docs\engine-selection.md"
Write-Host "  - Never rent a GPU."
Write-Host ""
"""


def _start_html() -> str:
    return """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Raster_Upscale · Export NVIDIA</title>
  <style>
    :root { color-scheme: light dark; font-family: ui-sans-serif, system-ui, sans-serif; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
      background: #0f1115; color: #e8eaed; }
    main { max-width: 34rem; padding: 2rem; text-align: center; }
    h1 { font-size: 1.35rem; font-weight: 650; margin: 0 0 .5rem; letter-spacing: -.02em; }
    p { color: #9aa0a6; line-height: 1.5; margin: 0 0 1.5rem; font-size: .95rem; }
    .btn {
      display: inline-block; width: min(100%, 20rem); padding: 1rem 1.25rem;
      border: 0; border-radius: 12px; font-size: 1.05rem; font-weight: 650;
      cursor: pointer; text-decoration: none; color: #0b0d10;
      background: linear-gradient(180deg, #76b900 0%, #5a8f00 100%);
      box-shadow: 0 8px 24px rgba(118,185,0,.25);
    }
    .btn:hover { filter: brightness(1.06); }
    .btn:active { transform: translateY(1px); }
    .secondary { margin-top: 1rem; font-size: .85rem; }
    .secondary a { color: #8ab4f8; }
    code { font-size: .85em; background: #1a1d24; padding: .15em .4em; border-radius: 4px; }
    ol { text-align: left; color: #c4c7ce; font-size: .9rem; line-height: 1.55; }
  </style>
</head>
<body>
<main>
  <h1>Raster_Upscale · pack NVIDIA</h1>
  <p>Transfère ce dossier sur le PC Windows + RTX, puis lance le smoke Real-PLKSR (CUDA).</p>
  <a class="btn" href="RUN_ME.ps1" download="RUN_ME.ps1">Export / Test NVIDIA</a>
  <p class="secondary">ou dans PowerShell&nbsp;:<br/>
    <code>powershell -ExecutionPolicy Bypass -File .\\RUN_ME.ps1</code>
  </p>
  <ol>
    <li>Installer Python 3.11+ sur Windows</li>
    <li>Ouvrir ce dossier sur la machine RTX</li>
    <li>Cliquer / lancer <code>RUN_ME.ps1</code></li>
    <li>Vérifier <code>doctor-nvidia.json</code> → <code>cuda_available: true</code></li>
    <li>Récupérer <code>evidence\\realplksr-smoke\\*.zip</code> vers le lab Mac</li>
  </ol>
  <p class="secondary"><a href="README_NVIDIA.md">README_NVIDIA.md</a> ·
    <a href="docs/engine-selection.md">classement Mac (référence)</a></p>
</main>
</body>
</html>
"""


def _readme_nvidia() -> str:
    return f"""# Pack NVIDIA · Raster_Upscale {__version__}

Paquet portable pour tester **Real-PLKSR** (et optionnellement **PiSA-SR**) sur Windows + GPU NVIDIA.

## Bouton principal

1. Copie tout ce dossier sur le PC RTX (USB / réseau).
2. Ouvre **`START.html`** → bouton vert **Export / Test NVIDIA**,  
   **ou** PowerShell :

```powershell
cd chemin\\vers\\ce\\dossier
powershell -ExecutionPolicy Bypass -File .\\RUN_ME.ps1
```

## Ce que fait `RUN_ME.ps1`

1. Crée `.venv`, installe `.[dev,spandrel]`, puis remplace la roue PyTorch CPU par la roue CUDA officielle si nécessaire
2. `raster-upscale doctor --require-cuda` → écrit `doctor-nvidia.json` et s'arrête si CUDA n'est pas disponible
3. Génère le corpus smoke si absent
4. Lance `scripts\\rtx\\realplksr-smoke.ps1` :
   - Real-PLKSR full-frame + tiled (`technical-seams` / alpha)
   - evidence ZIPs sous `evidence\\realplksr-smoke\\`
   - blind A/B full vs tiled sous `evaluations\\realplksr-full-vs-tiled\\`
5. Tente PiSA si configuré (sinon ignore)

## Prérequis Windows

- Windows 10/11
- NVIDIA driver récent + GPU CUDA
- Python **3.11 ou 3.12** (pas 3.9)
- ~10 Go disque (checkpoints + venv)

## Après le run

Sur le PC NVIDIA :

```powershell
.\\.venv\\Scripts\\python.exe -m raster_upscale bundle verify evidence\\realplksr-smoke\\realplksr-full-frame.zip
.\\.venv\\Scripts\\python.exe -m raster_upscale bundle verify evidence\\realplksr-smoke\\realplksr-tiled.zip
```

Rapporter vers le lab Mac :

- `evidence\\realplksr-smoke\\*.zip`
- `doctor-nvidia.json`
- (optionnel) votes dans `evaluations\\realplksr-full-vs-tiled\\`

Contexte classement Apple (déjà mesuré) : `docs\\engine-selection.md`.

## PiSA-SR (optionnel)

Voir `docs\\pisasr-setup.md`. Variables d’environnement requises avant `scripts\\pisasr\\run-smoke.ps1`.

## Licence

Real-PLKSR NomosWebPhoto : **CC-BY-4.0** (acceptation explicite au fetch).  
PiSA / SD 2.1 : licences séparées — ne pas inférer.
"""


def build_nvidia_export(
    repo_root: Path,
    output_directory: Path,
    *,
    include_corpus: bool = True,
    include_mac_context: bool = True,
    make_zip: bool = True,
    on_conflict: ConflictPolicy = ConflictPolicy.FAIL,
) -> dict[str, Any]:
    """Assemble the NVIDIA pack under ``output_directory``."""
    repo_root = repo_root.resolve()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    pack_name = f"raster-upscale-nvidia-{stamp}"
    requested_pack_root = output_directory.resolve() / pack_name
    resolution = resolve_destination(requested_pack_root, policy=on_conflict)
    pack_root = resolution.destination
    pack_name = pack_root.name
    if resolution.skipped:
        existing_zip = pack_root.parent / f"{pack_name}.zip"
        return {
            "pack_directory": str(pack_root),
            "zip": str(existing_zip) if existing_zip.is_file() else None,
            "manifest": {},
            "skipped": True,
        }
    if resolution.overwrites and pack_root.exists():
        shutil.rmtree(pack_root)
    pack_root.mkdir(parents=True)

    copied: list[str] = []
    missing: list[str] = []

    for rel in _REPO_FILES:
        src = repo_root / rel
        if src.exists():
            _copy_path(src, pack_root / rel)
            copied.append(rel)
        else:
            missing.append(rel)

    for rel in _REPO_TREES:
        src = repo_root / rel
        if src.exists():
            _copy_path(src, pack_root / rel)
            copied.append(rel)
        else:
            missing.append(rel)

    for rel in _OPTIONAL_TREES:
        if rel.startswith("corpus/") and not include_corpus:
            continue
        if rel.startswith("evaluations/") and not include_mac_context:
            continue
        src = repo_root / rel
        if src.exists():
            _copy_path(src, pack_root / rel)
            copied.append(rel)

    # Ensure nvidia-export doc exists even if not yet in tree when packing from old tree
    docs_nvidia = pack_root / "docs" / "nvidia-export.md"
    if not docs_nvidia.is_file():
        _write_text(docs_nvidia, "# See README_NVIDIA.md\n")

    _write_text(pack_root / "RUN_ME.ps1", _run_me_ps1())
    _write_text(pack_root / "START.html", _start_html())
    _write_text(pack_root / "README_NVIDIA.md", _readme_nvidia())

    manifest = {
        "schema_version": 1,
        "kind": "nvidia-export-pack",
        "raster_upscale_version": __version__,
        "created_at": datetime.now(UTC).isoformat(),
        "pack_name": pack_name,
        "entrypoints": ["START.html", "RUN_ME.ps1", "README_NVIDIA.md"],
        "copied": copied,
        "missing": missing,
        "primary_smoke": "scripts/rtx/realplksr-smoke.ps1",
        "optional_smoke": "scripts/pisasr/run-smoke.ps1",
        "bring_back": [
            "evidence/realplksr-smoke/*.zip",
            "doctor-nvidia.json",
            "evaluations/realplksr-full-vs-tiled/ (optional votes)",
        ],
    }
    _write_text(
        pack_root / "EXPORT_MANIFEST.json",
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
    )

    zip_path: Path | None = None
    if make_zip:
        zip_path = pack_root.parent / f"{pack_name}.zip"
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path in pack_root.rglob("*"):
                if path.is_file():
                    zf.write(path, path.relative_to(pack_root.parent).as_posix())
        manifest["zip"] = str(zip_path)

    return {
        "pack_directory": str(pack_root),
        "zip": str(zip_path) if zip_path else None,
        "manifest": manifest,
        "skipped": False,
    }
