param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$Python = "",
    [string]$TorchIndexUrl = "https://download.pytorch.org/whl/cu130"
)

# PyPI installs the CPU-only PyTorch wheel on Windows. Replace only torch and
# torchvision with the official CUDA 13.0 variants after installing project extras.

$ErrorActionPreference = "Stop"
if (-not $Python) {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
}
if (-not (Test-Path $Python)) {
    throw "Core Python not found at $Python. Create .venv and install project extras first."
}

Write-Host "Installing official PyTorch CUDA wheels from $TorchIndexUrl" -ForegroundColor Cyan
& $Python -m pip install --upgrade --force-reinstall --no-deps `
    "torch>=2.13,<3" "torchvision>=0.28,<1" `
    --index-url $TorchIndexUrl
if ($LASTEXITCODE -ne 0) {
    throw "PyTorch CUDA wheel installation failed with exit code $LASTEXITCODE."
}

& $Python -c "import torch; print(f'torch={torch.__version__} cuda_runtime={torch.version.cuda}'); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CUDA unavailable'); raise SystemExit(0 if torch.cuda.is_available() else 2)"
if ($LASTEXITCODE -ne 0) {
    throw "The CUDA wheel is installed, but PyTorch still cannot use CUDA. Check nvidia-smi and the NVIDIA driver."
}

Write-Host "PyTorch CUDA is ready." -ForegroundColor Green
