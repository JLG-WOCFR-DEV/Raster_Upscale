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
& $Python -m raster_upscale doctor --json | Out-File -Encoding utf8 $Doctor
Write-Host "Wrote $Doctor"

& $Smoke -ProjectRoot $ProjectRoot -Python $Python `
    -OutputRoot $Output -EvidenceRoot $Evidence -EvaluationRoot $Evaluation `
    -SkipDownload:$SkipDownload

if (-not $SkipPiSA) {
    $pisa = Join-Path $ProjectRoot "scripts\pisasr\run-smoke.ps1"
    if (Test-Path $pisa) {
        Write-Host "PiSA research smoke (optional; skip if LICENSE/hash still open)" -ForegroundColor Yellow
        try { & $pisa } catch { Write-Host "PiSA skipped/failed: $_" -ForegroundColor DarkYellow }
    }
}

Write-Host ""
Write-Host "Copy back to the Mac lab:" -ForegroundColor Cyan
Write-Host "  $Doctor"
Write-Host "  $Evidence"
Write-Host "  $Evaluation"
Write-Host "Never rent a GPU. Timings here are the only S10 evidence."
