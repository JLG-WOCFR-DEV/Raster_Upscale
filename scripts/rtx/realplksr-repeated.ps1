param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")),
    [string]$Python = "",
    [int]$Warmup = 2,
    [int]$Repeats = 5,
    [switch]$SkipDownload
)

# Raster_Upscale · RTX 4080 repeated Real-PLKSR measurement.
# Local GPU only. Never rent. Never pay. Not an S10 quality claim.

$ErrorActionPreference = "Stop"
if ($Warmup -lt 0) { throw "Warmup cannot be negative." }
if ($Repeats -lt 3) { throw "Repeats must be at least 3 so p50/p95 have a protocol." }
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

function Assert-RequiredArtifact {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Label
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Required $Label is missing: $Path"
    }
}

function Assert-PublishedTiming {
    param(
        [Parameter(Mandatory = $true)]$Summary,
        [Parameter(Mandatory = $true)][string]$SummaryPath
    )
    if (-not $Summary.published_timings) {
        throw "Machine summary has no published timings: $SummaryPath"
    }
    foreach ($Row in @($Summary.published_timings)) {
        foreach ($Field in @(
                "case_id",
                "model_id",
                "resolved_dtype",
                "input_width",
                "input_height",
                "output_width",
                "output_height",
                "warmup_count",
                "measured_count",
                "warm_p50_seconds",
                "warm_p95_seconds"
            )) {
            if ($null -eq $Row.$Field -or $Row.$Field -eq "") {
                throw "Published timing is missing $Field in $SummaryPath"
            }
        }
        if ($Row.measured_count -lt 3) {
            throw "Published timing measured_count is below protocol minimum in $SummaryPath"
        }
        if ($Row.PSObject.Properties.Name -contains "pareto") {
            throw "Pareto output is forbidden until a shared quality floor exists: $SummaryPath"
        }
    }
}

$Corpus = Join-Path $ProjectRoot "corpus\smoke-v0.2\corpus.json"
$OutputRoot = Join-Path $ProjectRoot "benchmarks\rtx-4080\realplksr-repeated"
$Doctor = Join-Path $ProjectRoot "doctor-rtx-4080.json"
$Cases = @("technical-seams", "technical-alpha")

New-Item -ItemType Directory -Force -Path $OutputRoot | Out-Null

$DoctorRaw = Invoke-RasterUpscale doctor --json --require-cuda
$DoctorText = ($DoctorRaw -join [Environment]::NewLine) + [Environment]::NewLine
[System.IO.File]::WriteAllText(
    $Doctor,
    $DoctorText,
    (New-Object System.Text.UTF8Encoding($false))
)
Assert-RequiredArtifact -Path $Doctor -Label "doctor receipt"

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
Assert-RequiredArtifact -Path $Corpus -Label "smoke corpus"

$LaneSpecs = @(
    @{
        Name = "full-frame"
        Params = @("--param", "tile_size=0", "--param", "tile_overlap=32")
    }
    @{
        Name = "tiled"
        Params = @("--param", "tile_size=96", "--param", "tile_overlap=32")
    }
)

$LaneSummaries = [ordered]@{}
foreach ($Lane in $LaneSpecs) {
    $LaneRoot = Join-Path $OutputRoot $Lane.Name
    New-Item -ItemType Directory -Force -Path $LaneRoot | Out-Null
    $MeasureArgs = @(
        "benchmark", "measure",
        "--corpus", $Corpus,
        "--model", "realplksr-nomos-webphoto-4x",
        "--device", "cuda",
        "--dtype", "bf16",
        "--output-root", $LaneRoot,
        "--warmup", "$Warmup",
        "--repeats", "$Repeats"
    )
    foreach ($Case in $Cases) {
        $MeasureArgs += @("--case", $Case)
    }
    $MeasureArgs += $Lane.Params
    $MeasureArgs += @("--json")

    $Measured = Invoke-RasterUpscaleJson @MeasureArgs
    $Session = [string]$Measured.result.session_directory
    if (-not $Session) {
        throw "Lane $($Lane.Name) did not return a session directory."
    }
    $SummaryPath = Join-Path $Session "machine-summary.json"
    $SessionPath = Join-Path $Session "session.json"
    Assert-RequiredArtifact -Path $SessionPath -Label "$($Lane.Name) session.json"
    Assert-RequiredArtifact -Path $SummaryPath -Label "$($Lane.Name) machine-summary.json"
    Assert-RequiredArtifact -Path (Join-Path $Session "hardware-receipt.json") -Label "$($Lane.Name) hardware receipt"
    foreach ($Case in $Cases) {
        Assert-RequiredArtifact `
            -Path (Join-Path $Session "measurements\$Case.json") `
            -Label "$($Lane.Name) $Case measurement"
        Assert-RequiredArtifact `
            -Path (Join-Path $Session "outputs\$Case\output.png") `
            -Label "$($Lane.Name) $Case output"
    }
    $Summary = Get-Content -LiteralPath $SummaryPath -Raw | ConvertFrom-Json
    Assert-PublishedTiming -Summary $Summary -SummaryPath $SummaryPath
    $LaneSummaries[$Lane.Name] = [ordered]@{
        session_directory = $Session
        machine_summary = $SummaryPath
        model_id = [string]$Summary.model_id
        device = [string]$Summary.device
        resolved_dtype = [string]$Summary.resolved_dtype
        driver_version = [string]$Summary.driver_version
        gpu_name = [string]$Summary.gpu_name
        warmup = [int]$Summary.protocol.warmup_count
        repeats = [int]$Summary.protocol.measured_count
        published_timings = $Summary.published_timings
        reasons = $Summary.reasons
    }
}

$IndexPath = Join-Path $OutputRoot "machine-summary.json"
$Index = [ordered]@{
    document_type = "repeated-measurement-index"
    schema_version = 1
    model_id = "realplksr-nomos-webphoto-4x"
    cases = $Cases
    warmup = $Warmup
    repeats = $Repeats
    lanes = $LaneSummaries
}
($Index | ConvertTo-Json -Depth 12) + [Environment]::NewLine |
    Set-Content -LiteralPath $IndexPath -Encoding utf8
Assert-RequiredArtifact -Path $IndexPath -Label "combined machine summary"

Write-Host ""
Write-Host "Repeated measurement output: $OutputRoot"
Write-Host "Machine summary:             $IndexPath"
Write-Host "These are smoke timings with warmup/repeats. Not an S10 Pareto and not a quality claim."
Write-Host "Never rent a GPU."
