[CmdletBinding()]
param(
    [string]$Python,
    [string]$EplanBin,
    [string]$EplanExecutable,
    [string]$Csc,
    [switch]$KeepRegistered,

    [Parameter(Position = 0, ValueFromRemainingArguments = $true)]
    [string[]]$JobArguments
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONIOENCODING = 'utf-8'

function Test-PythonCandidate {
    param([string]$Path, [string[]]$Prefix = @())
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $version = & $Path @Prefix --version 2>&1
        if ($LASTEXITCODE -ne 0) { return $false }
        $match = [regex]::Match("$version", 'Python\s+(\d+)\.(\d+)')
        if (-not $match.Success) { return $false }
        $major = [int]$match.Groups[1].Value
        $minor = [int]$match.Groups[2].Value
        return ($major -gt 3 -or ($major -eq 3 -and $minor -ge 10))
    } catch { return $false }
}

function Find-Python {
    $candidates = [System.Collections.Generic.List[object]]::new()
    if ($Python) {
        $candidates.Add([pscustomobject]@{ Path = (Resolve-Path -LiteralPath $Python).Path; Prefix = @() })
    }
    if ($env:CODEX_PYTHON) {
        $candidates.Add([pscustomobject]@{ Path = $env:CODEX_PYTHON; Prefix = @() })
    }
    foreach ($commandName in @('python3', 'python')) {
        $command = Get-Command $commandName -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command -and $command.Source) {
            $candidates.Add([pscustomobject]@{ Path = $command.Source; Prefix = @() })
        }
    }
    $launcher = Get-Command 'py' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher -and $launcher.Source) {
        $candidates.Add([pscustomobject]@{ Path = $launcher.Source; Prefix = @('-3') })
    }
    $profile = if ($env:USERPROFILE) { $env:USERPROFILE } else { [Environment]::GetFolderPath('UserProfile') }
    $candidates.Add([pscustomobject]@{
        Path = (Join-Path $profile '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
        Prefix = @()
    })
    foreach ($candidate in $candidates) {
        if (Test-PythonCandidate -Path $candidate.Path -Prefix $candidate.Prefix) { return $candidate }
    }
    throw 'Python 3.10 or newer was not found. Pass -Python <python.exe>.'
}

function Invoke-Driver {
    param([string[]]$Arguments)
    $selected = Find-Python
    $driver = Join-Path $PSScriptRoot 'eplan_job.py'
    $prefix = [string[]]$selected.Prefix
    $driverOutput = & $selected.Path @prefix $driver @Arguments
    $driverExitCode = $LASTEXITCODE
    foreach ($line in @($driverOutput)) {
        [Console]::Out.WriteLine([string]$line)
    }
    return $driverExitCode
}

function Invoke-EplanProcess {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -Wait -PassThru -WindowStyle Hidden
    return [int]$process.ExitCode
}

if (-not $JobArguments -or $JobArguments.Count -eq 0) {
    throw 'Expected a command: probe, validate, generate, build, execute, or verify.'
}

$command = $JobArguments[0].ToLowerInvariant()
if ($command -eq 'probe') {
    & (Join-Path $PSScriptRoot 'probe_eplan.ps1') -AsJson
    exit $LASTEXITCODE
}

if ($command -in @('validate', 'generate', 'verify')) {
    $exitCode = Invoke-Driver -Arguments $JobArguments
    exit $exitCode
}

if ($JobArguments.Count -lt 2) {
    throw "Command '$command' requires a manifest path."
}
$manifestPath = (Resolve-Path -LiteralPath $JobArguments[1] -ErrorAction Stop).Path

if ($command -eq 'build') {
    $parameters = @{ Manifest = $manifestPath }
    if ($EplanBin) { $parameters.EplanBin = $EplanBin }
    if ($Csc) { $parameters.Csc = $Csc }
    & (Join-Path $PSScriptRoot 'build_eplan_addin.ps1') @parameters
    exit $LASTEXITCODE
}

if ($command -ne 'execute') {
    throw "Unknown command '$command'."
}

$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$manifestDirectory = (Resolve-Path -LiteralPath (Split-Path $manifestPath -Parent)).Path
$dllPath = [IO.Path]::GetFullPath([string]$manifest.files.dll)
$sourcePath = [IO.Path]::GetFullPath([string]$manifest.files.source)
$buildReportPath = [IO.Path]::GetFullPath([string]$manifest.files.build_report)
$statusPath = [IO.Path]::GetFullPath([string]$manifest.files.status)
$targetProject = [IO.Path]::GetFullPath([string]$manifest.target.project)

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

if ([string]$manifest.manifest_version -ne '1.0') {
    throw "Unsupported or missing manifest_version: $($manifest.manifest_version)"
}
if ($manifest.safety.project_copy_confirmed -ne $true -or $manifest.safety.require_exclusive -ne $true) {
    throw 'Manifest safety confirmation is missing. Regenerate from a spec that confirms a copied project and exclusive execution.'
}
foreach ($artifact in @(
    @{ Path = $sourcePath; Label = 'Generated source' },
    @{ Path = $dllPath; Label = 'Generated DLL' },
    @{ Path = $buildReportPath; Label = 'Build report' },
    @{ Path = $statusPath; Label = 'Status file' }
)) {
    Assert-DirectChildPath -Path $artifact.Path -Label $artifact.Label
}
if (-not [string]::Equals((Split-Path $dllPath -Leaf), [string]$manifest.assembly.file_name, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Generated DLL file name does not match assembly.file_name in the manifest.'
}
if (-not [IO.Path]::IsPathRooted($targetProject) -or [IO.Path]::GetExtension($targetProject) -ne '.elk') {
    throw "Target project must be an absolute .elk path: $targetProject"
}

if (-not (Test-Path -LiteralPath $dllPath -PathType Leaf)) {
    throw "Generated add-in DLL was not found. Run build first: $dllPath"
}
if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
    throw "Generated C# source was not found: $sourcePath"
}
if (-not (Test-Path -LiteralPath $buildReportPath -PathType Leaf)) {
    throw "Build report was not found. Run build first: $buildReportPath"
}
$sourceSha256 = (Get-FileHash -LiteralPath $sourcePath -Algorithm SHA256).Hash.ToLowerInvariant()
if (-not [string]::Equals($sourceSha256, [string]$manifest.artifacts.source_sha256, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Generated C# source hash does not match the manifest. Regenerate and rebuild the job.'
}
$buildReport = Get-Content -LiteralPath $buildReportPath -Raw -Encoding UTF8 | ConvertFrom-Json
$dllSha256 = (Get-FileHash -LiteralPath $dllPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ([string]$buildReport.status -ne 'success' -or
    -not [string]::Equals([IO.Path]::GetFullPath([string]$buildReport.manifest), $manifestPath, [StringComparison]::OrdinalIgnoreCase) -or
    -not [string]::Equals([IO.Path]::GetFullPath([string]$buildReport.output_dll), $dllPath, [StringComparison]::OrdinalIgnoreCase) -or
    -not [string]::Equals([string]$buildReport.source_sha256, $sourceSha256, [StringComparison]::OrdinalIgnoreCase) -or
    -not [string]::Equals([string]$buildReport.dll_sha256, $dllSha256, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Build report or artifact hashes do not match this manifest. Rebuild before execution.'
}
if (-not (Test-Path -LiteralPath $targetProject -PathType Leaf)) {
    throw "Target project does not exist: $targetProject"
}

if (-not $EplanExecutable) {
    $probe = (& (Join-Path $PSScriptRoot 'probe_eplan.ps1') -AsJson | ConvertFrom-Json)
    $targetVersion = [string]$manifest.target.eplan_version
    $candidates = @($probe.installations)
    if ($targetVersion -and $targetVersion -ne 'auto') {
        $candidates = @($candidates | Where-Object { ([string]$_.version).StartsWith($targetVersion) })
    }
    if ($EplanBin) {
        $binFull = (Resolve-Path -LiteralPath $EplanBin).Path
        $candidates = @($candidates | Where-Object { [string]::Equals([string]$_.platform_bin, $binFull, [StringComparison]::OrdinalIgnoreCase) })
    }
    $selected = $candidates | Where-Object { $_.electric_executable } | Select-Object -First 1
    if (-not $selected) {
        throw "No EPLAN Electric P8 executable matches version '$targetVersion'. Pass -EplanExecutable."
    }
    $EplanExecutable = [string]$selected.electric_executable
}
$EplanExecutable = (Resolve-Path -LiteralPath $EplanExecutable -ErrorAction Stop).Path

if (Test-Path -LiteralPath $statusPath -PathType Leaf) {
    Remove-Item -LiteralPath $statusPath -Force
}

$registerArgs = @(
    '/NoSplash', '/Auto', '/Quiet',
    'EplApiModuleAction',
    ('/register:"{0}"' -f $dllPath)
)
$registerExit = Invoke-EplanProcess -Executable $EplanExecutable -Arguments $registerArgs
if ($registerExit -ne 0) {
    [Console]::Error.WriteLine("Warning: EPLAN add-in registration returned exit code $registerExit. Continuing because EPLAN can return a nonzero code for unrelated installed add-ins; the tokenized status file remains authoritative.")
}

$executeArgs = @(
    '/NoSplash', '/Auto', '/Quiet',
    'ProjectAction',
    ('/PROJECTNAME:"{0}"' -f $targetProject),
    '/OpenMode:Exclusive',
    ('/Action:{0}' -f [string]$manifest.action.name),
    ('/StatusFile:"{0}"' -f $statusPath)
)
$executeExit = Invoke-EplanProcess -Executable $EplanExecutable -Arguments $executeArgs

$verifyExit = Invoke-Driver -Arguments @('verify', $manifestPath)
if ($verifyExit -ne 0) {
    throw "EPLAN execution could not be verified (process exit code $executeExit). The add-in remains registered for diagnosis."
}

if (-not $KeepRegistered) {
    $unregisterArgs = @(
        '/NoSplash', '/Auto', '/Quiet',
        'EplApiModuleAction',
        ('/unregister:"{0}"' -f [string]$manifest.assembly.title)
    )
    $unregisterExit = Invoke-EplanProcess -Executable $EplanExecutable -Arguments $unregisterArgs
    if ($unregisterExit -ne 0) {
        [Console]::Error.WriteLine("Warning: EPLAN add-in unregistration returned exit code $unregisterExit.")
    }
}

exit 0
