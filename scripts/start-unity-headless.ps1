<#
.SYNOPSIS
    Starts the Unity Pipeline project in persistent headless batch mode.
.DESCRIPTION
    Uses the installed Unity Editor executable to run unity-project-mcp with
    -batchmode with GPU rendering and the HeadlessPipelineBootstrap entry point.
    The Unity project writes its authenticated Pipeline port descriptor to
    unity-project-mcp/Library/Pipeline/.unity-pipeline-port. The process is
    intentionally left running; use -Stop or manage-servers.ps1 to stop it.
.PARAMETER Stop
    Stop the headless Unity process recorded in output/runtime/unity-headless.pid.
.PARAMETER Status
    Print the headless process and Pipeline descriptor status.
#>
[CmdletBinding()]
param(
    [switch]$Stop,
    [switch]$Status
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$UnityProject = Join-Path $ProjectRoot 'unity-project-mcp'
$RuntimeDir = Join-Path $ProjectRoot 'output\runtime'
$LogDir = Join-Path $ProjectRoot 'output\logs'
$PidFile = Join-Path $RuntimeDir 'unity-headless.pid'
$LogFile = Join-Path $LogDir 'unity-headless.log'
$PortFile = Join-Path $UnityProject 'Library\Pipeline\.unity-pipeline-port'

New-Item -ItemType Directory -Force -Path $RuntimeDir, $LogDir | Out-Null

function Get-UnityExecutable {
    $configured = $env:UNITY_EXECUTABLE
    if ($configured -and (Test-Path -LiteralPath $configured)) { return $configured }

    # Editor installs live in several layouts: Hub's
    # 'C:\Program Files\Unity\Hub\Editor\<ver>\Editor\Unity.exe', the Unity
    # CLI 1.x layout 'C:\Program Files\Unity <ver>\Editor\Unity.exe', and
    # whatever root `unity install-path` currently points at (this machine:
    # D:\Unity\Editors, because C: is nearly full). The Hub\Editor dir itself
    # is often empty, so glob known shapes rather than recursing Program Files.
    $exes = @(
        # CLI 1.x layout: 'C:\Program Files\Unity <ver>\Editor\Unity.exe'
        Get-ChildItem 'C:\Program Files\Unity*\Editor\Unity.exe' -ErrorAction SilentlyContinue
    ) + @(
        # Hub layout: 'C:\Program Files\Unity\Hub\Editor\<ver>\Editor\Unity.exe'
        Get-ChildItem 'C:\Program Files\Unity\Hub\Editor\*\Editor\Unity.exe' -ErrorAction SilentlyContinue
    )

    # Whatever root `unity install-path` points at (this machine: D:\Unity\Editors,
    # because C: is nearly full). Dedicated to editors, so a shallow recurse is cheap.
    $unityCmd = Get-Command unity -ErrorAction SilentlyContinue
    if ($unityCmd) {
        try {
            $ip = (unity install-path --get --format json | ConvertFrom-Json).data.path
            if ($ip -and (Test-Path -LiteralPath $ip)) {
                $exes += Get-ChildItem -LiteralPath $ip -Filter Unity.exe -Recurse -Depth 3 -ErrorAction SilentlyContinue
            }
        } catch { }
    }
    $exes = @($exes | ForEach-Object { $_.FullName } | Select-Object -Unique)
    if (-not $exes) {
        throw 'Unity.exe not found. Set UNITY_EXECUTABLE to the Unity Editor executable.'
    }

    # Prefer the version the project pins; otherwise take the newest install.
    # Opening with a different version makes Unity rewrite ProjectVersion.txt.
    $projectVersion = $null
    $versionFile = Join-Path $UnityProject 'ProjectSettings\ProjectVersion.txt'
    if (Test-Path -LiteralPath $versionFile) {
        $m = Select-String -LiteralPath $versionFile -Pattern 'm_EditorVersion:\s*(\S+)' |
            Select-Object -First 1
        if ($m) { $projectVersion = $m.Matches[0].Groups[1].Value }
    }

    $parsed = foreach ($exe in $exes) {
        $ver = if ($exe -match '\\?(\d+\.\d+\.\d+[abfp]\d+)(?:\\|$)') { $Matches[1] } else { $null }
        [PSCustomObject]@{ Path = $exe; Version = $ver }
    }
    $exact = $parsed | Where-Object { $_.Version -eq $projectVersion } | Select-Object -First 1
    if ($exact) { return $exact.Path }

    $best = $parsed |
        Where-Object { $_.Version } |
        Sort-Object { [version]($_.Version -replace '[abfp]\d+$', '') } -Descending |
        Select-Object -First 1
    if (-not $best) { return $exes[0] }
    if ($projectVersion) {
        Write-Warning "Project pins Unity $projectVersion but it is not installed; launching $($best.Version). Unity will upgrade ProjectVersion.txt."
    }
    return $best.Path
}

function Get-HeadlessProcess {
    $candidatePids = @()
    if (Test-Path -LiteralPath $PidFile) {
        $pidText = (Get-Content -LiteralPath $PidFile -Raw).Trim()
        if ($pidText -match '^\d+$') { $candidatePids += [int]$pidText }
    }
    $candidatePids += @(Get-CimInstance Win32_Process -Filter "Name='Unity.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match [regex]::Escape($UnityProject) } |
        Select-Object -ExpandProperty ProcessId)
    foreach ($candidatePid in ($candidatePids | Select-Object -Unique)) {
        $process = Get-Process -Id $candidatePid -ErrorAction SilentlyContinue
        if ($process) { return $process }
    }
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
    return $null
}

if ($Status) {
    $process = Get-HeadlessProcess
    [PSCustomObject]@{
        Running = [bool]$process
        Pid = if ($process) { $process.Id } else { $null }
        UnityProject = $UnityProject
        PipelineDescriptor = if (Test-Path -LiteralPath $PortFile) { $PortFile } else { $null }
        Log = $LogFile
    } | Format-List
    exit 0
}

if ($Stop) {
    $process = Get-HeadlessProcess
    if (-not $process) { Write-Host 'Headless Unity is not running.'; exit 0 }
    Stop-Process -Id $process.Id -Force
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped headless Unity PID $($process.Id)."
    exit 0
}

$existing = Get-HeadlessProcess
if ($existing) { Write-Host "Headless Unity already running (PID $($existing.Id))."; exit 0 }
if (-not (Test-Path -LiteralPath $UnityProject)) { throw "Unity project not found: $UnityProject" }

$unity = Get-UnityExecutable
Remove-Item -LiteralPath $PortFile -Force -ErrorAction SilentlyContinue
$unityArgs = "-batchmode -projectPath `"$UnityProject`" -executeMethod NativeMediaStudio.HeadlessPipelineBootstrap.Start -logFile `"$LogFile`""
$process = Start-Process -FilePath $unity -ArgumentList $unityArgs -WorkingDirectory $UnityProject -WindowStyle Hidden -PassThru
$process.Id | Set-Content -LiteralPath $PidFile -Encoding ascii
Write-Host "Started headless Unity PID $($process.Id)."
Write-Host "Waiting for Pipeline descriptor: $PortFile"
$deadline = (Get-Date).AddMinutes(5)
while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $PortFile) {
        Write-Host "Unity Pipeline descriptor is ready."
        Get-Content -LiteralPath $PortFile
        exit 0
    }
    Start-Sleep -Seconds 2
}
throw "Timed out waiting for Unity Pipeline descriptor. See $LogFile"
