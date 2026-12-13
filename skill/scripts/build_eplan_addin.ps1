[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Manifest,

    [string]$EplanBin,
    [string]$Csc
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$manifestPath = (Resolve-Path -LiteralPath $Manifest -ErrorAction Stop).Path
$manifestData = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$manifestDirectory = (Resolve-Path -LiteralPath (Split-Path $manifestPath -Parent)).Path

function Assert-DirectChildPath {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Label
    )
    $parent = [IO.Path]::GetFullPath((Split-Path $Path -Parent))
    if (-not [string]::Equals($parent, $manifestDirectory, [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label must be a direct child of the manifest directory: $Path"
    }
}

if ([string]$manifestData.manifest_version -ne '1.0') {
    throw "Unsupported or missing manifest_version: $($manifestData.manifest_version)"
}

if (-not $manifestData.files.source -or -not $manifestData.files.dll) {
    throw 'Manifest does not contain files.source and files.dll.'
}

$sourcePath = [IO.Path]::GetFullPath([string]$manifestData.files.source)
$dllPath = [IO.Path]::GetFullPath([string]$manifestData.files.dll)
Assert-DirectChildPath -Path $sourcePath -Label 'Generated source'
Assert-DirectChildPath -Path $dllPath -Label 'Generated DLL'
if (-not [string]::Equals((Split-Path $dllPath -Leaf), [string]$manifestData.assembly.file_name, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Generated DLL file name does not match assembly.file_name in the manifest.'
}
if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
    throw "Generated C# source was not found: $sourcePath"
}
$sourceSha256 = (Get-FileHash -LiteralPath $sourcePath -Algorithm SHA256).Hash.ToLowerInvariant()
$expectedSourceSha256 = [string]$manifestData.artifacts.source_sha256
if (-not $expectedSourceSha256 -or -not [string]::Equals($sourceSha256, $expectedSourceSha256, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Generated C# source hash does not match the manifest. Regenerate the job instead of building modified source.'
}

if (-not $EplanBin) {
    $probeScript = Join-Path $PSScriptRoot 'probe_eplan.ps1'
    $probe = (& $probeScript -AsJson | ConvertFrom-Json)
    $targetVersion = [string]$manifestData.target.eplan_version
    $candidates = @($probe.installations | Where-Object { $_.api_assemblies_present })
    if ($targetVersion -and $targetVersion -ne 'auto') {
        $candidates = @($candidates | Where-Object { ([string]$_.version).StartsWith($targetVersion) })
    }
    $selected = $candidates | Select-Object -First 1
    if (-not $selected) {
        throw "No API-ready EPLAN installation matches target version '$targetVersion'. Pass -EplanBin explicitly."
    }
    $EplanBin = [string]$selected.platform_bin
    if (-not $Csc) {
        $Csc = [string]$probe.compiler
    }
}

$EplanBin = (Resolve-Path -LiteralPath $EplanBin -ErrorAction Stop).Path
if (-not $Csc) {
    $Csc = @(
        'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe',
        'C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe'
    ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
}
if (-not $Csc -or -not (Test-Path -LiteralPath $Csc -PathType Leaf)) {
    throw 'A .NET Framework C# compiler was not found. Pass -Csc <csc.exe>.'
}
$Csc = (Resolve-Path -LiteralPath $Csc).Path

function Resolve-RequiredAssembly {
    param([string[]]$Names)
    foreach ($name in $Names) {
        $candidate = Join-Path $EplanBin $name
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }
    throw "Required EPLAN API assembly was not found in '$EplanBin': $($Names -join ', ')"
}

$references = @(
    Resolve-RequiredAssembly -Names @('Eplan.EplApi.AF.dll', 'Eplan.EplApi.AFu.dll')
    Resolve-RequiredAssembly -Names @('Eplan.EplApi.Base.dll', 'Eplan.EplApi.Baseu.dll')
    Resolve-RequiredAssembly -Names @('Eplan.EplApi.DataModel.dll', 'Eplan.EplApi.DataModelu.dll')
    Resolve-RequiredAssembly -Names @('Eplan.EplApi.HEServices.dll', 'Eplan.EplApi.HEServicesu.dll')
)

$dllDirectory = Split-Path $dllPath -Parent
if (-not (Test-Path -LiteralPath $dllDirectory -PathType Container)) {
    [void](New-Item -ItemType Directory -Path $dllDirectory)
}

$compilerArgs = @('/nologo', '/target:library', '/optimize+', '/platform:anycpu', "/out:$dllPath")
foreach ($reference in $references) {
    $compilerArgs += "/reference:$reference"
}
$compilerArgs += $sourcePath

& $Csc @compilerArgs
$exitCode = $LASTEXITCODE

$reportPath = if ($manifestData.files.build_report) {
    [IO.Path]::GetFullPath([string]$manifestData.files.build_report)
} else {
    Join-Path (Split-Path $manifestPath -Parent) 'build-report.json'
}
Assert-DirectChildPath -Path $reportPath -Label 'Build report'
$dllSha256 = if ($exitCode -eq 0 -and (Test-Path -LiteralPath $dllPath -PathType Leaf)) {
    (Get-FileHash -LiteralPath $dllPath -Algorithm SHA256).Hash.ToLowerInvariant()
} else { $null }
$report = [ordered]@{
    status       = if ($exitCode -eq 0 -and (Test-Path -LiteralPath $dllPath -PathType Leaf)) { 'success' } else { 'failure' }
    exit_code    = $exitCode
    manifest     = $manifestPath
    source       = $sourcePath
    output_dll   = $dllPath
    source_sha256 = $sourceSha256
    dll_sha256   = $dllSha256
    eplan_bin    = $EplanBin
    compiler     = $Csc
    references   = $references
    generated_at = [DateTime]::UtcNow.ToString('o')
}
$report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $reportPath -Encoding UTF8

if ($exitCode -ne 0 -or -not (Test-Path -LiteralPath $dllPath -PathType Leaf)) {
    throw "EPLAN add-in compilation failed with exit code $exitCode. See $reportPath"
}

$report | ConvertTo-Json -Depth 6
