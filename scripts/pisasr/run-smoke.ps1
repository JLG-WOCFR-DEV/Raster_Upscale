param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$CorePython = ""
)

$ErrorActionPreference = "Stop"
if (-not $CorePython) {
    $CorePython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
}
if (-not (Test-Path $CorePython)) {
    throw "Core Python environment not found at $CorePython. Run scripts\bootstrap.ps1 first."
}
foreach ($Name in @(
    "RASTER_UPSCALE_PISASR_PYTHON",
    "RASTER_UPSCALE_PISASR_REPO",
    "RASTER_UPSCALE_PISASR_SD21",
    "RASTER_UPSCALE_PISASR_CHECKPOINT"
)) {
    if (-not [Environment]::GetEnvironmentVariable($Name)) {
        throw "Required environment variable is missing: $Name"
    }
}

function Get-LatestSession([string]$Root) {
    $Session = Get-ChildItem -Path $Root -Directory |
        Where-Object { Test-Path (Join-Path $_.FullName "session.json") } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $Session) {
        throw "No benchmark session was created under $Root"
    }
    return $Session.FullName
}

$Corpus = Join-Path $ProjectRoot "corpus\smoke-v0.2\corpus.json"
$Output = Join-Path $ProjectRoot "benchmarks\pisasr-smoke"
$Evidence = Join-Path $ProjectRoot "evidence\pisasr-smoke"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null

if (-not (Test-Path $Corpus)) {
    & $CorePython -m raster_upscale corpus generate-smoke --output (Split-Path $Corpus -Parent)
}

& $CorePython -m raster_upscale benchmark run `
    --corpus $Corpus `
    --model pisasr `
    --model-path $env:RASTER_UPSCALE_PISASR_CHECKPOINT `
    --device cuda `
    --dtype fp16 `
    --output-root $Output `
    --case phone-jpeg-01 `
    --case portrait-01 `
    --param mode=adjustable `
    --param lambda_pix=1.0 `
    --param lambda_sem=1.0 `
    --param color_fix=wavelet `
    --fail-fast

$Session = Get-LatestSession $Output
& $CorePython -m raster_upscale bundle create `
    --session $Session `
    --output (Join-Path $Evidence "pisasr-balanced.zip") `
    --overwrite

Write-Host ""
Write-Host "Session: $Session"
Write-Host "Bundle:  $(Join-Path $Evidence 'pisasr-balanced.zip')"
