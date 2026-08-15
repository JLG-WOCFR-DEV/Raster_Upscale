param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$Python = "",
    [string]$OutputRoot = "",
    [string]$EvidenceRoot = "",
    [string]$EvaluationRoot = "",
    [switch]$SkipDownload
)

$ErrorActionPreference = "Stop"
if (-not $Python) {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
}
if (-not (Test-Path $Python)) {
    throw "Core Python environment not found at $Python. Run scripts\bootstrap.ps1 first."
}

function Invoke-RasterUpscale {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & $Python -m raster_upscale @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "raster-upscale $($Arguments -join ' ') failed with exit code $LASTEXITCODE."
    }
}

function Invoke-RasterUpscaleJson {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $Raw = Invoke-RasterUpscale @Arguments
    try {
        return (($Raw -join [Environment]::NewLine) | ConvertFrom-Json)
    } catch {
        throw "raster-upscale returned invalid JSON for $($Arguments -join ' '): $_"
    }
}

$Corpus = Join-Path $ProjectRoot "corpus\smoke-v0.2\corpus.json"
if (-not $OutputRoot) { $OutputRoot = Join-Path $ProjectRoot "benchmarks\realplksr-smoke" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $ProjectRoot "evidence\realplksr-smoke" }
if (-not $EvaluationRoot) { $EvaluationRoot = Join-Path $ProjectRoot "evaluations\realplksr-full-vs-tiled" }
$Output = $OutputRoot
$Evidence = $EvidenceRoot
$Evaluation = $EvaluationRoot
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null

Invoke-RasterUpscale doctor --require-cuda
Invoke-RasterUpscale models validate
if (-not $SkipDownload) {
    Invoke-RasterUpscale models fetch realplksr-nomos-webphoto-4x `
        --accept-license CC-BY-4.0
}
Invoke-RasterUpscale models verify realplksr-nomos-webphoto-4x

if (-not (Test-Path $Corpus)) {
    Invoke-RasterUpscale corpus generate-smoke `
        --output (Split-Path $Corpus -Parent)
}

$FullRoot = Join-Path $Output "full-frame"
$TiledRoot = Join-Path $Output "tiled"

# One full-frame run establishes an untiled reference for the same technical image.
$FullBenchmark = Invoke-RasterUpscaleJson benchmark run `
    --corpus $Corpus `
    --model realplksr-nomos-webphoto-4x `
    --device cuda `
    --dtype bf16 `
    --output-root $FullRoot `
    --case technical-seams `
    --param tile_size=0 `
    --param tile_overlap=32 `
    --param allow_tf32=false `
    --fail-fast `
    --json
$FullSession = [string]$FullBenchmark.result.session_directory
if (-not $FullSession -or -not (Test-Path (Join-Path $FullSession "session.json"))) {
    throw "Full-frame benchmark JSON did not identify a valid session directory."
}

# The tiled run declares all core boundaries; 0.4+ computes residual seam diagnostics.
$TiledBenchmark = Invoke-RasterUpscaleJson benchmark run `
    --corpus $Corpus `
    --model realplksr-nomos-webphoto-4x `
    --device cuda `
    --dtype bf16 `
    --output-root $TiledRoot `
    --case technical-seams `
    --case technical-alpha `
    --param tile_size=96 `
    --param tile_overlap=32 `
    --param allow_tf32=false `
    --fail-fast `
    --json
$TiledSession = [string]$TiledBenchmark.result.session_directory
if (-not $TiledSession -or -not (Test-Path (Join-Path $TiledSession "session.json"))) {
    throw "Tiled benchmark JSON did not identify a valid session directory."
}

Invoke-RasterUpscale bundle create `
    --session $FullSession `
    --output (Join-Path $Evidence "realplksr-full-frame.zip") `
    --overwrite
Invoke-RasterUpscale bundle create `
    --session $TiledSession `
    --output (Join-Path $Evidence "realplksr-tiled.zip") `
    --overwrite

# Blindly compare the common seam sentinel before revealing which side is tiled.
Invoke-RasterUpscale evaluation create `
    --session $FullSession `
    --session $TiledSession `
    --case technical-seams `
    --output $Evaluation `
    --overwrite

Write-Host ""
Write-Host "Full-frame session: $FullSession"
Write-Host "Tiled session:      $TiledSession"
Write-Host "Evidence bundles:   $Evidence"
Write-Host "Blind evaluation:   $(Join-Path $Evaluation 'index.html')"
