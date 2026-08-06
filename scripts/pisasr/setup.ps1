param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$EnvironmentRoot = "",
    [string]$RepositoryRoot = "",
    [string]$TorchIndexUrl = "https://download.pytorch.org/whl/cu118"
)

$ErrorActionPreference = "Stop"
$Revision = "9c76e12e261d1980148738a0cff41e5e27d18c9f"

if (-not $EnvironmentRoot) {
    $EnvironmentRoot = Join-Path $ProjectRoot ".venvs\pisasr"
}
if (-not $RepositoryRoot) {
    $RepositoryRoot = Join-Path $ProjectRoot ".external\PiSA-SR"
}

Write-Host "Creating isolated Python 3.10 environment: $EnvironmentRoot"
py -3.10 -m venv $EnvironmentRoot
$Python = Join-Path $EnvironmentRoot "Scripts\python.exe"
& $Python -m pip install --upgrade pip setuptools wheel

$RepositoryParent = Split-Path $RepositoryRoot -Parent
New-Item -ItemType Directory -Force -Path $RepositoryParent | Out-Null
if (-not (Test-Path (Join-Path $RepositoryRoot ".git"))) {
    git clone https://github.com/csslc/PiSA-SR.git $RepositoryRoot
}
git -C $RepositoryRoot fetch --all --tags
git -C $RepositoryRoot checkout --detach $Revision

Write-Host "Installing the CUDA stack expected by the pinned upstream revision."
& $Python -m pip install `
    "torch==2.0.1" `
    "torchvision==0.15.2" `
    --index-url $TorchIndexUrl

# The upstream file pins Torch again. Pip will retain the already installed exact version.
& $Python -m pip install -r (Join-Path $RepositoryRoot "requirements.txt")
& $Python -m pip install "pydantic>=2.10,<3"
& $Python -m pip install --no-deps --ignore-requires-python -e $ProjectRoot

Write-Host ""
Write-Host "Environment created. In the PowerShell session used for benchmarks, set:"
Write-Host ('$env:RASTER_UPSCALE_PISASR_PYTHON = "{0}"' -f $Python)
Write-Host ('$env:RASTER_UPSCALE_PISASR_REPO = "{0}"' -f $RepositoryRoot)
Write-Host '$env:RASTER_UPSCALE_PISASR_SD21 = "C:\path\to\stable-diffusion-2-1-base"'
Write-Host '$env:RASTER_UPSCALE_PISASR_CHECKPOINT = "C:\path\to\pisa_sr.pkl"'
Write-Host ""
Write-Host "Then validate with:"
Write-Host "raster-upscale models list"
Write-Host "raster-upscale benchmark run --corpus corpus\smoke-v0.2\corpus.json --model pisasr --device cuda --dtype fp16 --limit 1"
