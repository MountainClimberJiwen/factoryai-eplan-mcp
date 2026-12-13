[CmdletBinding()]
param(
    [switch]$AsJson
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

function Get-EplanRegistryRecords {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Product
    )

    $roots = @(
        "HKLM:\SOFTWARE\EPLAN\EPLAN W3\$Product",
        "HKLM:\SOFTWARE\WOW6432Node\EPLAN\EPLAN W3\$Product",
        "HKCU:\SOFTWARE\EPLAN\EPLAN W3\$Product"
    )

    $records = foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root -PathType Container)) {
            continue
        }

        foreach ($key in Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue) {
            $properties = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
            if (-not $properties) {
                $properties = [pscustomobject]@{}
            }

            $executable = [string]$properties.'SystemStartUp.Main'
            $startupKey = Join-Path $key.PSPath 'SystemStartUp'
            if (-not $executable -and (Test-Path -LiteralPath $startupKey -PathType Container)) {
                $startup = Get-ItemProperty -LiteralPath $startupKey -ErrorAction SilentlyContinue
                if ($startup) {
                    $executable = [string]$startup.Main
                }
            }
            if ($executable) {
                $executable = [Environment]::ExpandEnvironmentVariables($executable.Trim('"'))
            }

            [pscustomobject]@{
                product    = $Product
                version    = [string]$key.PSChildName
                executable = $executable
                registry   = [string]$key.Name
            }
        }
    }

    @($records | Sort-Object version, executable -Unique)
}

function Resolve-ApiAssembly {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Bin,

        [Parameter(Mandatory = $true)]
        [string[]]$Names
    )

    foreach ($name in $Names) {
        $candidate = Join-Path $Bin $name
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }
    return $null
}

function Get-FrameworkBaseline {
    param([string]$Version)

    $first = 0
    $second = 0
    $parts = $Version -split '\.'
    [void][int]::TryParse($parts[0], [ref]$first)
    if ($parts.Count -gt 1) {
        [void][int]::TryParse($parts[1], [ref]$second)
    }

    if ($first -ge 2024) { return 'net481' }
    if ($first -ge 2010) { return 'net472' }
    if ($first -lt 2 -or ($first -eq 2 -and $second -le 8)) { return 'net452' }
    return 'net472'
}

$electricRecords = @(Get-EplanRegistryRecords -Product 'Electric P8')
$platformRecords = @(Get-EplanRegistryRecords -Product 'Platform')

$installations = foreach ($electric in $electricRecords) {
    $platform = $platformRecords |
        Where-Object { $_.version -eq $electric.version } |
        Select-Object -First 1

    $electricExe = $electric.executable
    $platformExe = if ($platform) { $platform.executable } else { $null }

    if (-not $platformExe -and $electricExe) {
        $electricVersionRoot = Split-Path (Split-Path $electricExe -Parent) -Parent
        $eplanRoot = Split-Path (Split-Path $electricVersionRoot -Parent) -Parent
        $derived = Join-Path $eplanRoot "Platform\$($electric.version)\Bin\EPLAN.exe"
        if (Test-Path -LiteralPath $derived -PathType Leaf) {
            $platformExe = $derived
        }
    }

    $platformBin = if ($platformExe) { Split-Path $platformExe -Parent } else { $null }
    $assemblies = [ordered]@{
        af         = if ($platformBin) { Resolve-ApiAssembly -Bin $platformBin -Names @('Eplan.EplApi.AF.dll', 'Eplan.EplApi.AFu.dll') } else { $null }
        base       = if ($platformBin) { Resolve-ApiAssembly -Bin $platformBin -Names @('Eplan.EplApi.Base.dll', 'Eplan.EplApi.Baseu.dll') } else { $null }
        data_model = if ($platformBin) { Resolve-ApiAssembly -Bin $platformBin -Names @('Eplan.EplApi.DataModel.dll', 'Eplan.EplApi.DataModelu.dll') } else { $null }
        he_services = if ($platformBin) { Resolve-ApiAssembly -Bin $platformBin -Names @('Eplan.EplApi.HEServices.dll', 'Eplan.EplApi.HEServicesu.dll') } else { $null }
    }
    $apiReady = -not (@($assemblies.Values | Where-Object { -not $_ }).Count -gt 0)

    [pscustomobject]@{
        version                = $electric.version
        electric_executable    = if ($electricExe -and (Test-Path -LiteralPath $electricExe -PathType Leaf)) { (Resolve-Path -LiteralPath $electricExe).Path } else { $electricExe }
        platform_executable    = if ($platformExe -and (Test-Path -LiteralPath $platformExe -PathType Leaf)) { (Resolve-Path -LiteralPath $platformExe).Path } else { $platformExe }
        platform_bin           = $platformBin
        target_framework       = Get-FrameworkBaseline -Version $electric.version
        api_assemblies         = [pscustomobject]$assemblies
        api_assemblies_present = $apiReady
        registry               = $electric.registry
    }
}

$installations = @(
    $installations |
        Sort-Object { try { [version]$_.version } catch { [version]'0.0' } } -Descending
)

$compilerCandidates = @(
    'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe',
    'C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe'
)
$compiler = $compilerCandidates |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1

$recommended = $installations |
    Where-Object { $_.electric_executable -and $_.api_assemblies_present } |
    Select-Object -First 1

$result = [pscustomobject]@{
    installed                  = ($installations.Count -gt 0)
    installations              = $installations
    recommended_version        = if ($recommended) { $recommended.version } else { $null }
    recommended_executable     = if ($recommended) { $recommended.electric_executable } else { $null }
    recommended_platform_bin   = if ($recommended) { $recommended.platform_bin } else { $null }
    compiler                   = $compiler
    license_status             = 'not_checked'
    production_signing_status  = 'not_checked'
}

if ($AsJson) {
    $result | ConvertTo-Json -Depth 8
} else {
    $result
}
