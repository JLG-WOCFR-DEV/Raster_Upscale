param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$Python = "",
    [switch]$SkipDownload,
    [switch]$SkipPiSA
)

# Raster_Upscale · RTX 4080 day script.
# Local GPU only. Never rent. Never pay. Write under benchmarks/rtx-4080/.

$ErrorActionPreference = "Stop"
if (-not $Python) {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
}
if (-not (Test-Path $Python)) {
    throw "Core Python not found at $Python. pip install -e '.[dev,spandrel,metrics]' first."
}

$Doctor = Join-Path $ProjectRoot "doctor-rtx-4080.json"
$Output = Join-Path $ProjectRoot "benchmarks\rtx-4080\realplksr-smoke"
$Evidence = Join-Path $ProjectRoot "evidence\rtx-4080"
$Evaluation = Join-Path $ProjectRoot "evaluations\rtx-4080\realplksr-full-vs-tiled"
$Smoke = Join-Path $ProjectRoot "scripts\rtx\realplksr-smoke.ps1"

Write-Host "RTX 4080 day · local only · no cloud" -ForegroundColor Cyan

Write-Host "Checking NVIDIA driver (nvidia-smi)..." -ForegroundColor Yellow
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) {
    throw "nvidia-smi not found. Install an NVIDIA driver, reboot, then retry. Do not rent a GPU."
}
& nvidia-smi
if ($LASTEXITCODE -ne 0) {
    throw "nvidia-smi failed. Fix the NVIDIA driver before the lab smoke."
}

Write-Host "Checking that this venv's torch sees CUDA..." -ForegroundColor Yellow
& $Python -c "import torch,sys; print('torch', torch.__version__, 'cuda', torch.version.cuda, 'available', torch.cuda.is_available()); sys.exit(0 if torch.cuda.is_available() else 2)"
if ($LASTEXITCODE -ne 0) {
    $Installer = Join-Path $ProjectRoot "scripts\rtx\install-pytorch-cuda.ps1"
    Write-Host "This venv has CPU torch. Install a CUDA wheel, then rerun:" -ForegroundColor Red
    Write-Host "  & $Installer -Python $Python"
    throw "cuda_available is false. Do not continue the smoke on CPU torch."
}

$DoctorJson = & $Python -m raster_upscale doctor --json --require-cuda
$DoctorExitCode = $LASTEXITCODE
$DoctorText = ($DoctorJson -join [Environment]::NewLine) + [Environment]::NewLine
[System.IO.File]::WriteAllText(
    $Doctor,
    $DoctorText,
    (New-Object System.Text.UTF8Encoding($false))
)
Write-Host "Wrote $Doctor"
if ($DoctorExitCode -ne 0) {
    $Installer = Join-Path $ProjectRoot "scripts\rtx\install-pytorch-cuda.ps1"
    throw "CUDA preflight failed. Run '& $Installer -Python $Python', then retry."
}

& $Smoke -ProjectRoot $ProjectRoot -Python $Python `
    -OutputRoot $Output -EvidenceRoot $Evidence -EvaluationRoot $Evaluation `
    -SkipDownload:$SkipDownload

if (-not $SkipPiSA) {
    $pisa = Join-Path $ProjectRoot "scripts\pisasr\run-smoke.ps1"
    if (Test-Path $pisa) {
        Write-Host "PiSA research smoke (optional; skip if LICENSE/hash still open)" -ForegroundColor Yellow
        try {
            & $pisa -ProjectRoot $ProjectRoot -CorePython $Python
        } catch {
            Write-Host "PiSA skipped/failed: $_" -ForegroundColor DarkYellow
        }
    }
}

Write-Host ""
Write-Host "Copy back to the Mac lab:" -ForegroundColor Cyan
Write-Host "  $Doctor"
Write-Host "  $Evidence"
Write-Host "  $(Join-Path $Evaluation 'evaluator-package.zip') (optional; keep answer-key.json separate)"
Write-Host "Never rent a GPU. These are smoke measurements; S10 requires repeated warm profiles."
