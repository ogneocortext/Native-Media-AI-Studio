<#
.SYNOPSIS
    Unified server management for Native Media AI Studio.
.DESCRIPTION
    Manages all services: Backend, Frontend, ComfyUI, Video Editor, Go Dashboard.
    Provides start, stop, restart, and status commands.
.PARAMETER Action
    Action to perform: start, stop, restart, status
.PARAMETER Services
    Services to manage: all, backend, frontend, comfyui, video, or a
    comma-separated list / string array (e.g. -Services backend,frontend).
    'all' means every managed service for status/stop/health, the core
    set (backend, frontend, go-studio) for start, and core plus any
    running optional service for restart. Optional services (comfyui,
    video, pocket, zonos3) start by name.
.EXAMPLE
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action status
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action start -Services all
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action start -Services backend,frontend
#>
#Requires -Version 7.6
[CmdletBinding()]

param(
    [Parameter(Mandatory=$true)]
[ValidateSet('start', 'stop', 'restart', 'status', 'health', 'update-comfyui', 'recover-gpu')]
[string]$Action,

    [ValidateSet('all', 'backend', 'frontend', 'comfyui', 'video', 'go-studio', 'atomic-chat', 'pocket', 'zonos3')]
    [string[]]$Services = @('all'),

    [switch]$NoOrphanScan,

    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot

# Load shared utilities (Resolve-*, Write-*, port helpers)
. (Join-Path $PSScriptRoot 'shared-utils.ps1')

$Ports = Get-PortsConfig -ProjectRoot $ProjectRoot

# Load tailnet configuration from config/local.json (machine-local, never committed).
$TailnetConfig = @{}
$TailnetConfigPath = Join-Path $ProjectRoot 'config' 'local.json'
if (Test-Path -LiteralPath $TailnetConfigPath) {
    $TailnetConfig = Get-Content -LiteralPath $TailnetConfigPath -Raw | ConvertFrom-Json
}
$TailnetIPv4 = $TailnetConfig.tailscale.ipv4
$TailnetHostname = $TailnetConfig.tailscale.hostname

# Service configuration
# Backend/GPU: dedicated studio env (standalone venv, decoupled from
# space-analyzer-cuda and from ComfyUI). ComfyUI service uses comfyui-cuda.
$envs = Get-PythonEnvs
$studioPython = $envs.StudioPython
$condaPython  = $envs.ComfyPython
$venvPython   = $envs.VenvPython

# Backend interpreter: the verified chain (studio > ComfyUI > project
# venv, each probed for the backend's runtime imports). A broken env
# would otherwise be launched and fail far from the cause. The probe
# costs ~1 s and only matters when the backend may be launched, so
# read-only actions (status/health/stop) keep the cheap path-existence
# chain - $backendPython is never executed by them.
$backendPython = if ($Action -in @('start', 'restart')) {
    Resolve-BackendPython
} else {
    if (Test-Path $studioPython) { $studioPython }
    elseif (Test-Path $condaPython) { $condaPython }
    else { $venvPython }
}
if (-not $backendPython) {
    Write-Err 'No Python environment found for the backend.'
    Write-Err 'Create one: py -V:3.11 -m venv D:\py-envs\nma-studio-cuda'
    exit 1
}

# ComfyUI interpreter: same idea, probed for what ComfyUI's main.py
# actually imports (torch). Verified when it may be launched; the
# read-only actions keep the cheap existence chain. A null resolution
# keeps the declared default so the service reports its own
# "Python not found" instead of a misleading downstream error.
$comfyPython = if ($Action -in @('start', 'restart')) {
    Resolve-ComfyUIPython
} else {
    if (Test-Path $condaPython) { $condaPython }
    elseif (Test-Path $studioPython) { $studioPython }
    else { $venvPython }
}
if (-not $comfyPython) { $comfyPython = $condaPython }

# Backend dev auto-reload: outer watchfiles watcher restarts uvicorn on .py
# changes. uvicorn's own --reload is deliberately not used - its Windows
# CTRL_C_EVENT-based restart wedges against this venv's launcher chain
# (the detached worker never receives the event, so the reloader blocks in
# join() forever), while watchfiles stops the child via TerminateProcess.
$backendTarget = Get-BackendTarget -Python $backendPython -Port $Ports.backend_port

# Launch through tools/run-in-job.py: it puts the whole tree in a
# kill-on-close Job Object, so when the backend crashes or is stopped
# every descendant (watchfiles -> uvicorn -> ffmpeg/blender/comfyui
# children) is reaped by the OS instead of orphaned. Degrades to a plain
# launch if the job cannot be created. Pre-quoted: the repo path has
# spaces and Start-Process does not quote ArgumentList elements itself.
$jobRunner = '"' + ((Join-Path $ProjectRoot 'tools\run-in-job.py') -replace '\\', '/') + '"'

$ServiceConfig = @{
    backend = @{
        Name = 'Backend'
        Port = $Ports.backend_port
        HealthPath = '/api/health'
        Python = $backendPython
        WorkingDir = Join-Path $ProjectRoot 'packages\backend'
        # --ignore-paths keeps .pyc recompiles and .pytest_cache writes from
        # restarting uvicorn; only real source edits should trigger reloads.
        Args = @($jobRunner, '-m', 'watchfiles', '--filter', 'python', '--ignore-paths', '__pycache__,.pytest_cache', '--target-type', 'command', $backendTarget)
        LogFile = 'backend.log'
        # CORS allowlist for Maya's cloud VM over the tailnet. The frontend
        # loads from ${TailnetHostname}:5173, so the browser sends
        # Origin: http://${TailnetHostname}:5173 on API requests.
        # Without PUBLIC_ORIGINS, the backend's CORS middleware rejects it.
        Environment = @{
            'PUBLIC_ORIGINS' = "http://${TailnetHostname}:5173,http://${TailnetHostname}:8004"
        }
        # Cold boot can take minutes (watchfiles -> uvicorn -> app init);
        # startup waits on actual port readiness (Wait-ForPort), with
        # process exit as the failure signal - no artificial deadline.
    }
    frontend = @{
        Name = 'Frontend'
        Port = $Ports.frontend_port
        HealthPath = '/'
        WorkingDir = Join-Path $ProjectRoot 'packages\frontend'
        LogFile = 'frontend.log'
        # Preferred: pnpm run dev
        Args = @('run', 'dev')
        # Fallback when package manager path has spaces: run vite directly via node
        NodeScript = Join-Path -Path $ProjectRoot -ChildPath 'packages', 'frontend', 'node_modules', 'vite', 'bin', 'vite.js'
        NodeArgs = @('--port', "$($Ports.frontend_port)")
        # Frontend cold start includes Vite dependency optimization
        # (measured 116s on 2026-12-06); startup waits on actual port
        # readiness, not a deadline.
    }
    comfyui = @{
        Name = 'ComfyUI'
        Port = $Ports.comfyui_port
        HealthPath = '/'
        Python = $comfyPython
        # Resolve ComfyUI project dir: COMFYUI_PROJECT_DIR env var, then a
        # sibling of the repo root (../ComfyUI), then the hardcoded fallback.
        # Never hardcode a machine-specific absolute path as the only option.
        WorkingDir = if ($env:COMFYUI_PROJECT_DIR) {
            $env:COMFYUI_PROJECT_DIR
        } elseif (Test-Path (Join-Path (Split-Path -Parent $ProjectRoot) 'ComfyUI')) {
            Join-Path (Split-Path -Parent $ProjectRoot) 'ComfyUI'
        } else {
            'D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI'
        }
                Args = @('main.py', '--port', "$($Ports.comfyui_port)", '--vram-headroom', '2', '--preview-method', 'none', '--disable-smart-memory', '--disable-pinned-memory', '--use-split-cross-attention', '--force-fp32', '--enable-cors-header')  # --force-fp32: Pascal (sm_61) FP16 = 1/64th FP32, fp16 VAE overflows to black images; --enable-cors-header: the frontend calls ComfyUI REST directly from the browser
        LogFile = 'comfyui.log'
        # Cold start is slow: ComfyUI-Manager prestartup alone is ~22s, then
        # custom-node import + torch/cuda init. Measured 2026-12-06: ~4 min to
        # bind loopback. Startup waits on actual port readiness (process
        # exit is the failure signal), not a deadline.
    }
    video = @{
        Name = 'Video Editor'
        Port = $Ports.video_editor_port
        HealthPath = '/'
        WorkingDir = Join-Path $ProjectRoot 'packages\video-editor'
        LogFile = 'video.log'
        # Preferred: pnpm run dev
        Args = @('run', 'dev')
        # Fallback: the package-local remotion CLI does not need a global npm.
        LocalCmd = Join-Path -Path $ProjectRoot -ChildPath 'packages', 'video-editor', 'node_modules', '.bin', 'remotion.cmd'
        LocalArgs = @('studio', '--no-open')
    }
    'atomic-chat' = @{
        Name = 'Atomic Chat'
        Port = $Ports.atomic_chat_port
        # /v1/models requires auth (401); /openapi.json is the unauthenticated liveness probe.
        HealthPath = '/openapi.json'
        LogFile = 'atomic-chat.log'
        # Atomic Chat is a desktop app (Electron/Jan-based) that exposes an
        # OpenAI-compatible API on port 1337. It is a native binary, not
        # Python or Node, so we launch it via LocalCmd with no args.
        LocalCmd = Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Atomic Chat\Atomic-Chat.exe'
        LocalArgs = @()
    }
    # go-studio (D70): one process hosting all eight loopback listeners
    # (dashboard 3847, media 3848, worker 3849, gateway 3850, ports 3851,
    # watcher 3852, mcp 3853, gpu 3854). The five legacy go-* binaries were
    # consolidated into go-studio under D70; their source directories were
    # removed and these listener names now refer to go-studio's ports.
    'go-studio' = @{
        Name = 'Go Studio'
        Port = $Ports.dashboard_port
        HealthPath = '/api/health'
        WorkingDir = $ProjectRoot
        LogFile = 'go-studio.log'
        LocalCmd = Join-Path $ProjectRoot 'bin' 'go-studio.exe'
        # T-PLT-224: 5s GPU poll (the code default is now 5s too), so the
        # nvidia-smi spawn rate drops on the current binary without
        # waiting for a go-studio rebuild.
        Environment = @{
            'GPU_POLL_MS' = '5000'
        }
    }
    pocket = @{
        Name = 'Pocket TTS'
        # Pocket binds to the Tailscale IP ($TailnetIPv4:8811), not loopback,
        # so the standard loopback port/health check does not apply. Startup
        # and health checks for Pocket probe both 127.0.0.1:8811 and
        # $TailnetIPv4:8811 directly in Start-StudioService.
        Port = 8811
        HealthPath = '/health'
        WorkingDir = Join-Path $ProjectRoot 'tools\pocket'
        LogFile = 'pocket.log'
        # Launched via pwsh start-pocket.ps1 (handled inline in
        # Start-StudioService, not via LocalCmd).
    }
    # zonos3-speak: Python sidecar wrapping the ggml ZONOS3-Mini CPU engine.
    # Permanent home is D:\Tools\zonos3-mini (weights + maya-emb.npy live
    # there, never in the repo). The sidecar binds 127.0.0.1:$zonos3_port,
    # spawns zonos3-server.exe on 127.0.0.1:1919 itself, and serves the
    # Pocket-compatible /speech contract for the "Maya (ZONOS)" voice.
    zonos3 = @{
        Name = 'ZONOS3-Mini TTS'
        Port = $Ports.zonos3_port
        HealthPath = '/health'
        Python = $studioPython
        WorkingDir = 'D:\Tools\zonos3-mini'
        Args = @('zonos3_speak.py')
        LogFile = 'zonos3.log'
        Environment = @{
            'ZONOS_SPEAK_PORT' = "$($Ports.zonos3_port)"
            'ZONOS_ENGINE_PORT' = '1919'
            'ZONOS_HEADROOM_DB' = '4'
        }
        # /health answers as soon as uvicorn binds (engine reports
        # "starting" until the ~1.1 GB weights finish loading on CPU).
    }
}

$LogDir = Join-Path $ProjectRoot 'output\logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$FrontendDir = Join-Path $ProjectRoot 'packages\frontend'

# --- GPU status --------------------------------------------------------------
# Queries nvidia-smi for utilization, temperature, power, and memory so the
# `health` action can surface a stuck CUDA context pinning the GPU (e.g. a
# long-running ComfyUI with an empty queue but 99% GPU-util and unattributed
# VRAM). Returns $null when nvidia-smi is unavailable or reports no GPU.
function Get-GpuStatus {
    try {
        $csv = & nvidia-smi --query-gpu=utilization.gpu,temperature.gpu,power.draw,memory.used,memory.total --format=csv,noheader,nounits 2>$null
        if (-not $csv) { return $null }
        $line = ($csv | Select-Object -First 1).Trim()
        if (-not $line) { return $null }
        $parts = $line -split ','
        if ($parts.Count -lt 5) { return $null }
        return @{
            Util     = [int]($parts[0].Trim())
            Temp     = [int]($parts[1].Trim())
            Power    = [double]($parts[2].Trim())
            MemUsed  = [int]($parts[3].Trim())
            MemTotal = [int]($parts[4].Trim())
        }
    } catch {
        return $null
    }
}

function Get-ServiceStatus {
    param([string]$ServiceName)
    $config = $ServiceConfig[$ServiceName]
    $port = $config.Port
    $healthPath = $config.HealthPath

    # Pocket binds the Tailscale IP and /health requires the per-launch
    # Bearer token, so the generic loopback probe can never see it.
    if ($ServiceName -eq 'pocket') {
        $up = Test-PocketUp
        if ($up) { return @{ Running = $true; State = 'running'; Port = $port } }
        return @{ Running = $false; State = 'stopped'; Port = $port }
    }

    # Delegates to shared-utils' Test-ServicePort — one implementation of
    # "health probe + listener check" (it already filters to conflicting
    # loopback/wildcard binds via Get-ServicePortListeners). The backend gets
    # a ManagedPattern so a foreign or hand-started server answering /api/health
    # reports SERVING-UNMANAGED instead of RUNNING — managed launches always
    # wrap uvicorn in watchfiles under run-in-job.py.
    $managedPattern = if ($ServiceName -eq 'backend') { 'watchfiles|run-in-job' } else { $null }
    # 4s probe: /api/health is cheap, but a busy single-worker uvicorn can
    # exceed the 2s default and a false negative reports a live server STOPPED.
    return Test-ServicePort -Port $port -HealthPath $healthPath -ManagedPattern $managedPattern -TimeoutSec 4
}

function Write-HealthPulse {
    param([string]$ServiceName, [string]$LogFile)
    $config = $ServiceConfig[$ServiceName]
    $port = $config.Port
    $healthPath = $config.HealthPath
    $url = "http://127.0.0.1:$($port)$($healthPath)"
    $start = Get-Date
    $ok = $false
    $error = $null
    try {
        $response = Invoke-RestMethod -Uri $url -Method Get -TimeoutSec 4 -ErrorAction Stop
        $ok = $true
    } catch {
        $error = $_.Exception.Message
    }
    $elapsed = (Get-Date) - $start
    $status = if ($ok) { 'OK' } else { 'FAIL' }
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1} {2} ({3}ms)" -f $start, $status, $url, $elapsed.TotalMilliseconds
    if ($error) { $line += " error=$error" }
    Add-Content -Path $LogFile -Value $line
}

function Test-ServiceHealthPulseLoop {
    param([string]$ServiceName, [int]$IntervalSec = 30)
    $config = $ServiceConfig[$ServiceName]
    $logFile = Join-Path $LogDir ($config.LogFile -replace '\.log$', '.health.log')
    while ($true) {
        try {
            Write-HealthPulse -ServiceName $ServiceName -LogFile $logFile
        } catch {
            # Swallow errors - health pulse is best-effort
        }
        Start-Sleep -Seconds $IntervalSec
    }
}

function Test-PocketUp {
    # Pocket TTS health check. /health requires the Bearer token that
    # tools/scripts/start-pocket.ps1 writes to pocket-token.txt on every
    # launch (the backend reads the same file via pocket.token_file), and
    # Pocket may bind 127.0.0.1 or the Tailscale IP depending on tailnet
    # availability — so probe both addresses with the token. If the token
    # file is missing (Pocket launched outside the script), fall back to a
    # bare TCP-listen check: a bound port means an instance exists and a
    # second launch would fail to bind anyway.
    $token = $null
    $tokenPath = 'D:\Tools\streaming-tts\pocket\pocket-token.txt'
    if (Test-Path $tokenPath) {
        try { $token = (Get-Content $tokenPath -Raw).Trim() } catch {}
    }
    foreach ($addr in @('127.0.0.1', $TailnetIPv4)) {
        try {
            $headers = @{}
            if ($token) { $headers['Authorization'] = "Bearer $token" }
            $resp = Invoke-WebRequest -Uri "http://$addr`:8811/health" `
                -Headers $headers -TimeoutSec 2 -UseBasicParsing
            if ($resp.StatusCode -eq 200) { return $true }
        } catch {}
    }
    return [bool](Get-NetTCPConnection -State Listen -LocalPort 8811 `
        -ErrorAction SilentlyContinue)
}

function Get-BackendReloadState {
    # Report whether the process holding the backend port sits under a live
    # watchfiles supervisor, derived from the actual process tree — not from
    # how the service was supposed to be started. Returns 'active',
    # 'inactive' (bare uvicorn: .py edits will not auto-reload), or
    # 'not_running'.
    param([int]$Port)
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if (-not $listeners) { return 'not_running' }
    $procs = @{}
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        ForEach-Object { $procs[[int]$_.ProcessId] = $_ }
    $sawBackend = $false
    foreach ($l in $listeners) {
        # A listener may be a proxy (e.g. tailscaled for tailscale serve), not
        # the backend itself — only a watchfiles ancestor anywhere in a
        # listener's chain counts as active.
        $current = [int]$l.OwningProcess
        $depth = 0
        while ($procs.ContainsKey($current) -and $depth -lt 8) {
            $proc = $procs[$current]
            if ($proc.CommandLine -match 'watchfiles') { return 'active' }
            if ($proc.CommandLine -match 'uvicorn|app\.main') { $sawBackend = $true }
            $current = [int]$proc.ParentProcessId
            $depth++
        }
    }
    # Port bound only by a proxy (tailscale serve) means no backend process.
    return $(if ($sawBackend) { 'inactive' } else { 'not_running' })
}

function Get-OrphanReloaders {
    # A `uvicorn --reload` (watchfiles) supervisor whose server child has died
    # keeps running: watchfiles waits for the next file change and respawns, so
    # killing the uvicorn child alone leaves a permanent no-op supervisor.
    # It holds no port, so Get-ServiceStatus reports the service as STOPPED and
    # `status` looks clean while the process tree leaks. Detect supervisors that
    # own no port and have no live server descendant.
    $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    $supervisors = $procs | Where-Object {
        $_.Name -eq 'python.exe' -and $_.CommandLine -match 'app\.main:app'
    }
    # The innermost process in the chain is the real server and owns the port.
    # Without this, it looks like a supervisor with no child and is flagged.
    $portHolders = @{}
    foreach ($c in (Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue)) {
        $portHolders[$c.OwningProcess] = $c.LocalPort
    }
    $orphans = @()
    foreach ($s in $supervisors) {
        if ($portHolders.ContainsKey($s.ProcessId)) { continue }
        $descendants = @()
        $frontier = @($s.ProcessId)
        while ($frontier.Count -gt 0) {
            $next = @()
            foreach ($p in $frontier) {
                $kids = @($procs | Where-Object { $_.ParentProcessId -eq $p })
                foreach ($k in $kids) { $descendants += $k; $next += $k.ProcessId }
            }
            $frontier = $next
        }
        # A healthy supervisor has a child that is the actual server process.
        $hasServer = @($descendants | Where-Object {
            $_.CommandLine -match 'app\.main:app' -and $_.ProcessId -ne $s.ProcessId
        }).Count -gt 0
        if (-not $hasServer) { $orphans += $s }
    }
    return $orphans
}

function Stop-StudioService {
    param([string]$ServiceName)
    $config = $ServiceConfig[$ServiceName]
    $port = $config.Port

    # uvicorn --reload spawns a reloader parent (cmdline contains `app.main:app`)
    # plus a child that actually binds the port. Kill the reloader parents first,
    # then reap listeners. Use Stop-ProcessTree so child processes (uvicorn
    # workers, etc.) are reaped too — not just the port owner.
    if ($ServiceName -eq 'backend') {
        $reloaders = Get-CimInstance Win32_Process -Filter 'Name="python.exe"' -ErrorAction SilentlyContinue |
                     Where-Object { $_.CommandLine -match 'app\.main:app' }
        if ($reloaders) {
            Write-Warn "Stopping $($config.Name) reloader PIDs: $(($reloaders | Select-Object -ExpandProperty ProcessId) -join ', ')"
            foreach ($r in $reloaders) {
                $null = Stop-ProcessTree -ProcessId $r.ProcessId -Force
            }
        }
    }

    # Also stop any tracked process for this service (covers processes started
    # by start-studio.ps1 that may share the same PID space).
    $tracked = Get-TrackedProcesses | Where-Object { $_.Service -eq $ServiceName }
    foreach ($t in $tracked) {
        Stop-TrackedProcess -ProcessId $t.ProcessId
    }

    # Reap all remaining *conflicting* listeners on the service port.
    # Get-ServicePortListeners excludes specific non-loopback binds
    # (tailscaled's tailnet `tailscale serve` address) — those cannot
    # block a loopback service and must never be killed. Repeated passes
    # tolerate Windows stale sockets (netstat can still show a LISTENING
    # entry for a dead PID until the socket is released) and any
    # respawned reloader children.
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $pids = Get-ServicePortListeners -Port $port |
                Select-Object -ExpandProperty OwningProcess -Unique
        if (-not $pids) { break }
        Write-Warn "Stopping $($config.Name) port listeners (PIDs: $($pids -join ', '), attempt $attempt)"
        foreach ($listenerPid in $pids) {
            $null = Stop-ProcessTree -ProcessId $listenerPid -Force
        }
        Start-Sleep -Seconds 1
    }

    if (Test-PortInUse -Port $port) {
        Write-Warn "$($config.Name): port $port still bound after stop (stale socket may take a few seconds to release)"
    } else {
        Write-Ok "$($config.Name) stopped (port $port free)"
        # Log exit code + time for backend so a silent death is visible
        if ($ServiceName -eq 'backend') {
            $stopLogFile = Join-Path $LogDir ($config.LogFile -replace '\.log$', '.stop.log')
            $stopTime = Get-Date
            $exitCode = $null
            $tracked = Get-TrackedProcesses | Where-Object { $_.Service -eq $ServiceName }
            foreach ($t in $tracked) {
                try {
                    $p = Get-Process -Id $t.ProcessId -ErrorAction Stop
                    $exitCode = $p.ExitCode
                } catch {
                    # Process already gone
                }
            }
            $exitInfo = if ($exitCode -ne $null) { "exitCode=$exitCode" } else { "exitCode=unknown" }
            $stopLine = "{0:yyyy-MM-dd HH:mm:ss} STOP {1} {2}" -f $stopTime, $config.Name, $exitInfo
            Add-Content -Path $stopLogFile -Value $stopLine
        }
    }
}

function Start-StudioService {
    param([string]$ServiceName)
    $config = $ServiceConfig[$ServiceName]
    $port = $config.Port

    # Pocket TTS binds to the Tailscale IP ($TailnetIPv4:8811), not loopback,
    # so the standard loopback port/health check does not apply. Handle it
    # with direct health probes on both possible addresses.
    if ($ServiceName -eq 'pocket') {
        $pocketUp = Test-PocketUp
        if ($pocketUp) {
            Write-Ok 'Pocket TTS already running'
            return
        }
        Write-Step 'Starting Pocket TTS'
        $pocketLauncher = Join-Path $ProjectRoot 'tools\scripts\start-pocket.ps1'
        $pocketProc = Start-Process -FilePath 'pwsh' `
            -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$pocketLauncher`"" `
            -WorkingDirectory $ProjectRoot `
            -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $LogDir 'pocket.out.log') `
            -RedirectStandardError (Join-Path $LogDir 'pocket.err.log') `
            -PassThru
        Register-StartedProcess -Process $pocketProc -Service 'pocket' -ServiceName 'Pocket TTS'
        # Pocket loads the TTS model before binding, so this can take ~30s.
        for ($i = 1; $i -le 45; $i++) {
            if (Test-PocketUp) { $pocketUp = $true; break }
            Start-Sleep -Seconds 1
        }
        if ($pocketUp) {
            Write-Ok 'Pocket TTS is running'
        } else {
            Write-Warn 'Pocket TTS did not become available within 45s'
        }
        return
    }

    # Check if already running (our service responding)
    $status = Get-ServiceStatus $ServiceName
    if ($status.Running) {
        Write-Ok "$($config.Name) already running on port $port"
        return
    }

    # Something answers the health probe but is not a managed process —
    # refuse rather than launch a duplicate that the backend's
    # single-instance mutex would reject anyway (or worse, split traffic).
    if ($status.State -eq 'serving-unmanaged') {
        Write-Err "$($config.Name) cannot start: port $port is already serving, but not a process manage-servers started or recognizes"
        Write-Err "Recovery: identify the owner (Get-NetTCPConnection -LocalPort $port) and stop it, or run 'scripts\manage-servers.ps1 -Action stop -Services $ServiceName'"
        return
    }

    # Port is either free or bound by something else. If it is bound by a
    # non-responding process, do NOT start a duplicate on a different port —
    # the user must free the port manually.
    if (Test-PortInUse -Port $port) {
        Write-Err "$($config.Name) cannot start: port $port is occupied by a non-responding process"
        Write-Err "Recovery: run 'scripts\manage-servers.ps1 -Action stop -Services $ServiceName' to free the port, then start again"
        return
    }

    # Pocket TTS: the backend reads the per-launch Bearer token from
    # pocket-token.txt (config key pocket.token_file) rather than from the
    # process environment. Pocket is started automatically with the backend
    # so voice endpoints work without any manual step. Pocket binds to the
    # Tailscale IP ($TailnetIPv4:8811) when available, falling back to
    # 127.0.0.1 — probe both addresses.
    if ($ServiceName -eq 'backend') {
        $pocketUp = Test-PocketUp
        if (-not $pocketUp) {
            Write-Step 'Pocket TTS not running — launching via start-pocket.ps1'
            $pocketLauncher = Join-Path $ProjectRoot 'tools\scripts\start-pocket.ps1'
            Rotate-ServiceLog -BasePath (Join-Path $LogDir 'pocket.out.log')
            Rotate-ServiceLog -BasePath (Join-Path $LogDir 'pocket.err.log')
            $pocketProc = Start-Process -FilePath 'pwsh' `
                -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$pocketLauncher`"" `
                -WorkingDirectory $ProjectRoot `
                -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $LogDir 'pocket.out.log') `
                -RedirectStandardError (Join-Path $LogDir 'pocket.err.log') `
                -PassThru
            Register-StartedProcess -Process $pocketProc -Service 'backend' -ServiceName 'Pocket TTS'
            # Pocket loads the TTS model before binding; wait for actual
            # readiness (or the launcher exiting), not a fixed window.
            while (-not $pocketUp -and (Get-Process -Id $pocketProc.Id -ErrorAction SilentlyContinue)) {
                if (Test-PocketUp) { $pocketUp = $true; break }
                Start-Sleep -Seconds 1
            }
            if (-not $pocketUp -and (Test-PocketUp)) { $pocketUp = $true }
            $pocketLog = Join-Path $LogDir 'pocket.startup.log'
            if ($pocketUp) {
                Write-Ok 'Pocket TTS is running'
                Write-ServiceLogLine -LogFile $pocketLog -Message 'Pocket TTS is running'
            } else {
                Write-Warn 'Pocket TTS launcher exited before Pocket became available — backend will start but /api/voice/pocket endpoints may fail until Pocket is up'
                Write-ServiceLogLine -LogFile $pocketLog -Message 'Pocket TTS launcher exited before Pocket became available'
            }
        }
    }

    Write-Step "Starting $($config.Name)"

    $logFile = Join-Path $LogDir $config.LogFile
    $errFile = Join-Path $LogDir ($config.LogFile -replace '\.log$', '.err.log')
    # Startup-timing mirror lines go to a sibling *.startup.log: the
    # service log itself is held by the service's redirect/logging
    # handles during startup and refuses concurrent appends then
    # (measured 2026-12-10: steady-state appends work, startup-phase
    # appends fail for tens of seconds).
    $startupLogFile = Join-Path $LogDir ($config.LogFile -replace '\.log$', '.startup.log')
    # Preserve the previous run's logs before Start-Process redirection
    # truncates them on spawn (crash diagnostics live there).
    Rotate-ServiceLog -BasePath $logFile
    Rotate-ServiceLog -BasePath $errFile

    if ($config.Python) {
        # Python-based service
        if (-not (Test-Path $config.Python)) {
            Write-Err "Python not found: $($config.Python)"
            return
        }
        $startParams = @{
            FilePath            = $config.Python
            ArgumentList        = $config.Args
            WorkingDirectory    = $config.WorkingDir
            WindowStyle         = 'Hidden'
            RedirectStandardOutput = $logFile
            RedirectStandardError  = $errFile
            PassThru            = $true
        }
        if ($config.Environment) {
            $startParams['Environment'] = $config.Environment
        }
        $proc = Start-Process @startParams
        Register-StartedProcess -Process $proc -Service $ServiceName -ServiceName $config.Name
    }
    elseif ($config.LocalCmd) {
        # Native binary service (Go dashboard, etc.)
        if (-not (Test-Path $config.LocalCmd)) {
            Write-Err "Binary not found: $($config.LocalCmd)"
            return
        }
        $nativeArgs = if ($config.LocalArgs) { @($config.LocalArgs) } else { @() }
        $startParams = @{
            FilePath = $config.LocalCmd
            WorkingDirectory = $config.WorkingDir
            WindowStyle = 'Hidden'
            RedirectStandardOutput = $logFile
            RedirectStandardError = $errFile
            PassThru = $true
        }
        if ($nativeArgs.Count -gt 0) { $startParams.ArgumentList = $nativeArgs }
        $proc = Start-Process @startParams
        Register-StartedProcess -Process $proc -Service $ServiceName -ServiceName $config.Name
    }
    else {
        # Node-based service. Prefer pnpm (workspace-aware), then npm, then fall back to
        # launching the package-local CLI directly (npm can be broken under fnm).
        $packageManager = Resolve-Pnpm
        if (-not $packageManager) { $packageManager = Resolve-Npm }
        
        if ($packageManager) {
            # Use package manager directly via Start-Process (handles spaces in path correctly)
            # instead of going through cmd.exe /c which breaks on paths with spaces
            $proc = Start-Process -FilePath $packageManager `
                -ArgumentList $config.Args `
                -WorkingDirectory $config.WorkingDir `
                -WindowStyle Hidden `
                -RedirectStandardOutput $logFile `
                -RedirectStandardError $errFile `
                -PassThru
            Register-StartedProcess -Process $proc -Service $ServiceName -ServiceName $config.Name
            # Log startup metadata: PID, start time, command line
            $startupMeta = "{0:yyyy-MM-dd HH:mm:ss} START {1} PID={2} cmd={3}" -f (Get-Date), $config.Name, $proc.Id, ($config.Args -join ' ')
            Add-Content -Path $startupLogFile -Value $startupMeta

            # Health pulse loop for backend: 30s /api/health probe logged to
            # backend.health.log so a silent death is visible in the log trail.
            if ($ServiceName -eq 'backend') {
                $healthLogFile = Join-Path $LogDir ($config.LogFile -replace '\.log$', '.health.log')
                $null = Start-Process -FilePath 'pwsh' `
                    -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', `
                        (Join-Path $ProjectRoot 'scripts\health-pulse.ps1'), `
                        '-ServiceName', $config.Name, `
                        '-Port', $config.Port, `
                        '-HealthPath', $config.HealthPath, `
                        '-LogFile', $healthLogFile, `
                        '-IntervalSec', 30 `
                    -WorkingDirectory $ProjectRoot `
                    -WindowStyle Hidden `
                    -PassThru
            }
        }
        elseif ($config.LocalCmd -and (Test-Path $config.LocalCmd)) {
            # e.g. video editor: node_modules\.bin\remotion.cmd studio
            $localArgString = ($config.LocalArgs | ForEach-Object { "`"$_`"" }) -join ' '
            $proc = Start-Process -FilePath 'cmd.exe' `
                -ArgumentList '/c', "`"$($config.LocalCmd)`" $localArgString" `
                -WorkingDirectory $config.WorkingDir `
                -WindowStyle Hidden `
                -RedirectStandardOutput $logFile `
                -RedirectStandardError $errFile `
                -PassThru
            Register-StartedProcess -Process $proc -Service $ServiceName -ServiceName $config.Name
        }
        elseif ($config.NodeScript -and (Test-Path $config.NodeScript)) {
            # e.g. frontend: node <repo>\node_modules\vite\bin\vite.js --port 5173
            $node = Resolve-NodeExe
            if (-not $node) {
                Write-Err "No working node.exe found (checked fnm default alias and PATH) - cannot start $($config.Name)"
                return
            }
            $nodeArgs = @("`"$($config.NodeScript)`"")
            $nodeArgs += $config.NodeArgs
            $proc = Start-Process -FilePath $node `
                -ArgumentList $nodeArgs `
                -WorkingDirectory $config.WorkingDir `
                -WindowStyle Hidden `
                -RedirectStandardOutput $logFile `
                -RedirectStandardError $errFile `
                -PassThru
            Register-StartedProcess -Process $proc -Service $ServiceName -ServiceName $config.Name
        }
        else {
            Write-Err "No working package manager, local CLI, or node script available for $($config.Name)"
            return
        }
    }

    Write-Host "  PID: $($proc.Id)" -ForegroundColor Gray

    # Wait for actual readiness, not a timer: Wait-ForPort returns the
    # moment the port listens (or the process exits, which fails fast).
    $portOpened = Wait-ForPort -Port $port -Name $config.Name -ProcessId $proc.Id -LogFile $startupLogFile
    if (-not $portOpened) {
        Write-Warn "$($config.Name) process $($proc.Id) exited before opening port $($config.Port)"
        return
    }

    # Confirm the service responds to HTTP (not just bound the port):
    # poll until it answers or the process exits - a bound-but-still-
    # booting service (lifespan running) is not a failure.
    $probeWaited = 0
    while (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue) {
        if (Test-ServiceRunning -Port $port -HealthPath $config.HealthPath -TimeoutSec 2) {
            Write-Ok "$($config.Name) responding on port $($config.Port)"
            Write-ServiceLogLine -LogFile $startupLogFile -Message "$($config.Name) responding on port $($config.Port) (probe waited ${probeWaited}s)"
            return
        }
        Start-Sleep -Seconds 1
        $probeWaited++
    }
    Write-Warn "$($config.Name) bound port $($config.Port) but exited before responding to HTTP"
    Write-ServiceLogLine -LogFile $startupLogFile -Message "$($config.Name) bound port $($config.Port) but exited before responding to HTTP (probe waited ${probeWaited}s)"
}

# Determine which services to manage
# $Services is a string array: a single -Services all, a comma list, or
# the array start-services.ps1 passes all bind correctly.
# atomic-chat is deliberately absent from 'all': it is a desktop GUI app
# whose API only comes up when the user launches Atomic-Chat.exe themselves,
# and Start-Process on the exe blocks the whole run. It stays in the
# ValidateSet so '-Services atomic-chat' still works for status/stop.
#
# 'all' is action-dependent (T-PLT-226). For status/stop/health it means
# every managed service, so nothing running can hide from a report or a
# shutdown. For start it means the core set only -- the same three
# start-services.ps1 launches by default. Before this, '-Action start
# -Services all' (the command the README, AGENTS.md, and the fleet skill
# files all teach) also launched ComfyUI, the video editor, and both TTS
# services, quietly undoing the T-PLT-224 idle diet: ~14 GB of loaded
# weights sitting in RAM for a backend+frontend test run. Optional
# services start by name ('-Services comfyui', '-Services zonos3', ...).
# For restart, 'all' means the core set plus any optional service that is
# currently running, so a restart never starts something that was off.
$allServices = @('backend', 'frontend', 'comfyui', 'video', 'go-studio', 'pocket', 'zonos3')
$coreServices = @('backend', 'frontend', 'go-studio')
$serviceList = if ($Services -contains 'all') {
    switch ($Action) {
        'start' { $coreServices }
        'restart' {
            $runningOptional = @($allServices | Where-Object {
                $_ -notin $coreServices -and (Get-ServiceStatus $_).Running
            })
            @($coreServices) + $runningOptional
        }
        default { $allServices }
    }
} else { $Services }

# Only dispatch the action when invoked directly. When dot-sourced (e.g. by
# start-studio.ps1) the caller invokes Start-StudioService / Stop-StudioService
# directly, reusing this script's service configs and health-check logic
# without duplicating them.
if ($PSBoundParameters.ContainsKey('Action')) {
    switch ($Action) {
    'status' {
        if ($Json) {
            # Machine-readable JSON output for agents.
            # NB: named $serviceEntries, not $services — PowerShell variables are
            # case-insensitive, so $services collides with the validated
            # [string[]]$Services param and every += fails ValidateSet.
            $serviceEntries = @()
            foreach ($svc in $serviceList) {
                $config = $ServiceConfig[$svc]
                $status = Get-ServiceStatus $svc
                $entry = @{
                    name = $config.Name
                    id = $svc
                    port = $config.Port
                    running = $status.Running
                    state = $status.State
                    note = $status.Note
                }
                if ($svc -eq 'backend') {
                    $entry['reload'] = Get-BackendReloadState -Port $config.Port
                }
                $serviceEntries += $entry
            }
            $tracked = Get-TrackedProcesses
            $trackedProcesses = if ($tracked) {
                foreach ($t in $tracked) {
                    $age = [int]((Get-Date) - $t.StartTime).TotalMinutes
                    @{
                        pid = $t.ProcessId
                        name = $t.Name
                        age_minutes = $age
                        service = $t.ServiceName
                    }
                }
            } else { @() }

            $orphans = if (-not $NoOrphanScan) { Get-OrphanReloaders } else { @() }
            $orphanProcesses = if ($orphans) {
                foreach ($o in $orphans) {
                    $age = [int]((Get-Date) - $o.CreationDate).TotalMinutes
                    @{
                        pid = $o.ProcessId
                        age_minutes = $age
                    }
                }
            } else { @() }

            $result = @{
                timestamp = (Get-Date).ToUniversalTime().ToString("o")
                services = $serviceEntries
                tracked_processes = $trackedProcesses
                orphan_reloaders = $orphanProcesses
            }
            $result | ConvertTo-Json -Depth 10
        } else {
            # Human-readable output
            Write-Host "`nService Status" -ForegroundColor Cyan
            Write-Host "===============" -ForegroundColor Cyan
            foreach ($svc in $serviceList) {
                $config = $ServiceConfig[$svc]
                $status = Get-ServiceStatus $svc
                $color = switch ($status.State) {
                    'running'             { 'Green' }
                    'serving-unmanaged'   { 'Yellow' }
                    default               { 'Red' }
                }
                $state = switch ($status.State) {
                    'running'             { 'RUNNING' }
                    'serving-unmanaged'   { 'SERVING-UNMANAGED' }
                    default               { 'STOPPED' }
                }
                Write-Host "  $($config.Name): " -NoNewline
                Write-Host $state -ForegroundColor $color -NoNewline
                Write-Host " (port $($config.Port))"
                if ($status.State -eq 'serving-unmanaged' -and $status.Note) {
                    Write-Host "    $($status.Note)" -ForegroundColor DarkYellow
                }
                if ($svc -eq 'backend') {
                    $reload = Get-BackendReloadState -Port $config.Port
                    $reloadText = switch ($reload) {
                        'active'   { 'reload: ACTIVE (watchfiles supervisor)' }
                        'inactive' { 'reload: INACTIVE (no watchfiles parent - .py edits will NOT auto-reload)' }
                        default    { 'reload: n/a (backend not running)' }
                    }
                    $reloadColor = switch ($reload) {
                        'active'   { 'Green' }
                        'inactive' { 'Yellow' }
                        default    { 'DarkGray' }
                    }
                    Write-Host "    $reloadText" -ForegroundColor $reloadColor
                }
            }
            Write-Host ""
            # Show any tracked processes (from start-studio.ps1 sessions).
            $tracked = Get-TrackedProcesses
            if ($tracked) {
                Write-Host "Tracked processes:" -ForegroundColor Cyan
                foreach ($t in $tracked) {
                    $age = [int]((Get-Date) - $t.StartTime).TotalMinutes
                    Write-Host "  PID $($t.ProcessId) $($t.Name) (started ${age}m ago, service: $($t.ServiceName))" -ForegroundColor Gray
                }
                Write-Host ""
            }
            if (-not $NoOrphanScan) {
                $orphans = Get-OrphanReloaders
                if ($orphans) {
                    Write-Host "Orphaned reloaders (no port held, safe to reap):" -ForegroundColor Yellow
                    foreach ($o in $orphans) {
                        $age = [int]((Get-Date) - $o.CreationDate).TotalMinutes
                        Write-Host "  pid $($o.ProcessId) (started ${age}m ago)" -ForegroundColor Yellow
                    }
                }
            } else {
                Write-Host "Orphan scan skipped (-NoOrphanScan). Run without the flag to scan." -ForegroundColor Gray
            }
        }
    }
    'start' {
        Write-Host "`nStarting services..." -ForegroundColor Cyan
        # Reap stale processes from previous sessions before starting anything,
        # so orphaned watchfiles/uvicorn/vite processes don't block new launches.
        Reap-StaleProcesses
        # Orphaned watchfiles supervisors hold no port and have no live server
        # child, so Reap-StaleProcesses' port-owner guard and project markers
        # never match them - they accumulate silently across sessions. Reap
        # them here; Get-OrphanReloaders only reports them in `status`.
        foreach ($orphan in (Get-OrphanReloaders)) {
            Write-Warn "Reaping orphaned reloader: PID $($orphan.ProcessId)"
            $null = Stop-ProcessTree -ProcessId $orphan.ProcessId -Force
        }
        # Sequential start: ForEach-Object -Parallel runspaces cannot see this
        # script's functions (Start-StudioService, Write-Warn, ...), so the
        # previous -Parallel version failed every service silently.
        # Clean up aged/empty log artifacts before starting anything, so log
        # clutter does not grow unboundedly across restarts.
        Cleanup-OldLogs -LogDir $LogDir
        foreach ($svc in $serviceList) {
            $config = $ServiceConfig[$svc]
            try {
                Start-StudioService $svc
            } catch {
                Write-Warn "Failed to start $($config.Name): $_"
            }
        }
        Sync-PortsConfigToFrontend -ProjectRoot $ProjectRoot -FrontendDir $FrontendDir
        Write-Host "`nAll requested services started." -ForegroundColor Green
    }
    'stop' {
        Write-Host "`nStopping services..." -ForegroundColor Yellow
        foreach ($svc in $serviceList) {
            $config = $ServiceConfig[$svc]
            try {
                Stop-StudioService $svc
            } catch {
                Write-Warn "Failed to stop $($config.Name): $_"
            }
        }
        # Stop any remaining tracked processes (e.g. started by start-studio.ps1
        # in a previous session, or processes that weren't tied to a service config).
        Stop-AllTrackedProcesses
        Write-Host "`nAll requested services stopped." -ForegroundColor Green
    }
    'restart' {
        Write-Host "`nRestarting services..." -ForegroundColor Cyan
        # Sequential stop-then-start (see 'start' for why -Parallel is unsafe here).
        foreach ($svc in $serviceList) {
            $config = $ServiceConfig[$svc]
            try {
                Stop-StudioService $svc
            } catch {
                Write-Warn "Failed to stop $($config.Name): $_"
            }
        }
        Start-Sleep -Milliseconds 500
        foreach ($svc in $serviceList) {
            $config = $ServiceConfig[$svc]
            try {
                Start-StudioService $svc
            } catch {
                Write-Warn "Failed to start $($config.Name): $_"
            }
        }
        Sync-PortsConfigToFrontend -ProjectRoot $ProjectRoot -FrontendDir $FrontendDir
        Write-Host "`nAll requested services restarted." -ForegroundColor Green
    }
    'health' {
        Write-Host "`nHealth Check" -ForegroundColor Cyan
        Write-Host "============" -ForegroundColor Cyan
        foreach ($svc in $serviceList) {
            $config = $ServiceConfig[$svc]
            $status = Get-ServiceStatus $svc
            if ($status.Running) {
                $health = Test-ServiceRunning -Port $config.Port -HealthPath $config.HealthPath
                $color = if ($health) { 'Green' } else { 'Yellow' }
                $state = if ($health) { 'HEALTHY' } else { 'PORT OPEN BUT NOT RESPONDING' }
                Write-Host "  $($config.Name): " -NoNewline
                Write-Host $state -ForegroundColor $color -NoNewline
                Write-Host " (port $($config.Port))"
            } else {
                Write-Host "  $($config.Name): " -NoNewline
                Write-Host "DOWN" -ForegroundColor Red -NoNewline
                Write-Host " (port $($config.Port))"
            }
        }

        # --- GPU status (detect stuck CUDA contexts pinning the GPU) ---
        $gpu = Get-GpuStatus
        if ($gpu) {
            $memPct = [int](100 * $gpu.MemUsed / $gpu.MemTotal)
            $gpuColor = if ($gpu.Util -gt 80) { 'Yellow' } else { 'Green' }
            Write-Host "  GPU: $($gpu.Util)% util, $($gpu.Temp)C, $($gpu.Power)W, $($gpu.MemUsed)/$($gpu.MemTotal) MiB ($memPct%)" -ForegroundColor $gpuColor
            if ($gpu.Util -gt 80) {
                Write-Host "    WARNING: GPU is pinned high ($($gpu.Util)%) with no apparent workload — a stuck CUDA context may be holding it." -ForegroundColor Yellow
                Write-Host "    Try recovery: scripts\manage-servers.ps1 -Action recover-gpu" -ForegroundColor Yellow
                Write-Host "    Or restart ComfyUI: scripts\manage-servers.ps1 -Action restart -Services comfyui" -ForegroundColor Yellow
                Write-Host "    If neither works, a full reboot is required (Windows WDDM limitation)." -ForegroundColor Yellow
            }
        } else {
            Write-Host "  GPU: nvidia-smi unavailable or no GPU detected" -ForegroundColor Gray
        }
        Write-Host ""
    }
    'recover-gpu' {
        Write-Host "`nGPU Recovery — Restarting NVIDIA Display Container" -ForegroundColor Cyan
        Write-Host "==================================================" -ForegroundColor Cyan
        Write-Host "This restarts the NVIDIA display driver container service, which can"
        Write-Host "clear stuck CUDA contexts pinning the GPU without a full reboot."
        Write-Host "Your screen may flicker or go black briefly — this is normal."
        Write-Host ""

        $svcName = 'NvDisplay.ContainerLocalSystem'
        $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
        if (-not $svc) {
            Write-Err "NVIDIA display service not found. A full reboot is required."
            break
        }

        try {
            Write-Host "Stopping $svcName..." -ForegroundColor Yellow
            Stop-Service -Name $svcName -Force -ErrorAction Stop
            Start-Sleep -Seconds 5
            Write-Host "Starting $svcName..." -ForegroundColor Yellow
            Start-Service -Name $svcName -ErrorAction Stop
            Start-Sleep -Seconds 8
        } catch {
            Write-Err "Failed to restart ${svcName}: $_"
            Write-Host "You may need to run this script as Administrator, or reboot your PC." -ForegroundColor Yellow
            break
        }

        # Re-check GPU status
        $gpu = Get-GpuStatus
        if ($gpu) {
            $memPct = [int](100 * $gpu.MemUsed / $gpu.MemTotal)
            if ($gpu.Util -le 20) {
                Write-Host "`nGPU recovered: $($gpu.Util)% util, $($gpu.Temp)C, $($gpu.Power)W, $($gpu.MemUsed)/$($gpu.MemTotal) MiB ($memPct%)" -ForegroundColor Green
                Write-Host "You can now restart services: scripts\manage-servers.ps1 -Action start -Services all" -ForegroundColor Green
            } else {
                Write-Host "`nGPU still pinned: $($gpu.Util)% util, $($gpu.Temp)C — recovery did not clear the context." -ForegroundColor Red
                Write-Host "A full reboot is required to clear the orphaned CUDA context." -ForegroundColor Red
            }
        } else {
            Write-Host "`nnvidia-smi unavailable after recovery attempt." -ForegroundColor Yellow
        }
        Write-Host ""
    }
    'update-comfyui' {
        Write-Host "`nTriggering ComfyUI Update" -ForegroundColor Cyan
        Write-Host "=========================" -ForegroundColor Cyan
        $comfyui = $ServiceConfig['comfyui']
        if (-not (Get-ServiceStatus 'comfyui').Running) {
            Write-Err "ComfyUI is not running. Start it first with: scripts\manage-servers.ps1 -Action start -Services comfyui"
            break
        }
        try {
            $body = @{} | ConvertTo-Json
            $response = Invoke-RestMethod -Uri "http://127.0.0.1:$($comfyui.Port)/api/services/comfyui/update" -Method POST -ContentType 'application/json' -Body $body -TimeoutSec 120
            $response | ConvertTo-Json -Depth 10 | Write-Host
            Write-Ok "ComfyUI update request sent. Monitor logs for progress."
        } catch {
            Write-Err "Update request failed: $_"
        }
    }
}
}
# End of action dispatcher (only runs when invoked directly).
