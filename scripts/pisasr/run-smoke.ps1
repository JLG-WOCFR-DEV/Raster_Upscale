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

function Invoke-RasterUpscale {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & $CorePython -m raster_upscale @Arguments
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
$Output = Join-Path $ProjectRoot "benchmarks\pisasr-smoke"
$Evidence = Join-Path $ProjectRoot "evidence\pisasr-smoke"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null

if (-not (Test-Path $Corpus)) {
    Invoke-RasterUpscale corpus generate-smoke --output (Split-Path $Corpus -Parent)
}

$Benchmark = Invoke-RasterUpscaleJson benchmark run `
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
    --fail-fast `
    --json

$Session = [string]$Benchmark.result.session_directory
if (-not $Session -or -not (Test-Path (Join-Path $Session "session.json"))) {
    throw "Benchmark JSON did not identify a valid session directory."
}
Invoke-RasterUpscale bundle create `
    --session $Session `
    --output (Join-Path $Evidence "pisasr-balanced.zip") `
    --overwrite

Write-Host ""
Write-Host "Session: $Session"
Write-Host "Bundle:  $(Join-Path $Evidence 'pisasr-balanced.zip')"
