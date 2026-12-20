<#
.SYNOPSIS
    Thin wrapper: launches managed background services via manage-servers.ps1.
.DESCRIPTION
    Preserves the original start-services UX (-ComfyUI / -VideoEditor)
    while delegating all actual process management to the canonical
    manage-servers.ps1 script to avoid duplicated startup logic.
.PARAMETER ComfyUI
    Also start ComfyUI as a background service.
.PARAMETER VideoEditor
    Also start the Video Editor as a background service.
.PARAMETER Services
    Additional service names to start (passed through to manage-servers.ps1),
    e.g. -Services backend,frontend.
.PARAMETER NoWatchdog
    Skip starting the resource watchdog process.
.EXAMPLE
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\start-services.ps1
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\start-services.ps1 -ComfyUI -VideoEditor
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\start-services.ps1 -Services backend,frontend
#>
#Requires -Version 7.6
[CmdletBinding()]

param(
    [switch]$ComfyUI,
    [switch]$VideoEditor,
    [string[]]$Services,
    [switch]$NoWatchdog
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot

# Dot-source shared utilities so Write-Err / Write-Ok / Write-Warn /
# Resolve-ToolsPython are available in this script's scope.
. (Join-Path $ProjectRoot 'scripts\shared-utils.ps1')

# atomic-chat is not auto-started: it is a desktop GUI app the owner launches
# manually; its API on :1337 comes up with the app. manage-servers still
# accepts '-Services atomic-chat' for status/stop.
# pocket and zonos3 are not auto-started either (T-PLT-224): both are TTS
# services that sit loaded in RAM from boot whether or not any voice work
# happens. Pocket starts on demand via POST /api/services/pocket/start;
# zonos3 starts with '-Services zonos3' when the ZONOS voice is wanted.
$services = @('backend', 'frontend', 'go-studio')
if ($ComfyUI) { $services += 'comfyui' }
if ($VideoEditor) { $services += 'video' }
if ($Services) { $services += $Services }
$services = $services | Select-Object -Unique

$manageScript = Join-Path $ProjectRoot 'scripts\manage-servers.ps1'
if (-not (Test-Path -LiteralPath $manageScript)) {
    Write-Err "Canonical manager not found: $manageScript"
    exit 1
}

Write-Host "`nStarting background services via manage-servers.ps1..." -ForegroundColor Cyan
& $manageScript -Action start -Services $services

# Resource watchdog: monitors RAM/commit charge and reaps orphaned worker
# processes (dead parent, >60 min old, not in the service allowlist).
# Logs to output\logs\resource-watchdog.jsonl. Skipped if already running.
if (-not $NoWatchdog) {
    $watchdogScript = Join-Path $ProjectRoot 'tools\resource-watchdog.py'
    $watchdogRunning = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'resource-watchdog\.py' }
    if (-not $watchdogRunning -and (Test-Path -LiteralPath $watchdogScript)) {
        $pythonCmd = Resolve-ToolsPython
        if ($pythonCmd) {
            $logDir = Join-Path $ProjectRoot 'output\logs'
            New-Item -ItemType Directory -Force -Path $logDir | Out-Null
            Start-Process -FilePath $pythonCmd `
                -ArgumentList @('tools\resource-watchdog.py', 'watch', '--interval', '60', '--reap', '--min-age', '60') `
                -WorkingDirectory $ProjectRoot `
                -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $logDir 'watchdog.out.log') `
                -RedirectStandardError (Join-Path $logDir 'watchdog.err.log')
            Write-Host "Resource watchdog started (log: output\logs\resource-watchdog.jsonl)" -ForegroundColor DarkGray
        } else {
            Write-Warn "No working Python interpreter found for resource watchdog - skipping"
        }
    }
}
