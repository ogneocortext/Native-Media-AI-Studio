<#
.SYNOPSIS
    Shared utility functions for Native Media AI Studio PowerShell scripts.
.DESCRIPTION
    Dot-source this file from other scripts to get common utilities:
    - Package manager resolution (Resolve-Npm, Resolve-Pnpm)
    - Node runtime resolution (Resolve-NodeExe)
    - Port configuration loading (Get-PortsConfig)
    - Port testing (Test-PortInUse, Test-ServiceRunning)
    - Process helpers (Start-ProcessSafe, Wait-ForPort, Get-LogTail, Stop-PortOwner)
    - Console output helpers (Write-Step, Write-Ok, Write-Warn, Write-Err)
.NOTES
    This module is intentionally free of side effects. Scripts that dot-source
    it must define $ProjectRoot before calling Get-PortsConfig.
#>

$ErrorActionPreference = 'Stop'

# Script-level cache so Python env resolution isn't re-probed on every call.
$script:PythonEnvCache = @{}

# ---------------------------------------------------------------------------
# Package manager / runtime resolution
# ---------------------------------------------------------------------------

function Resolve-Executable {
    <#
    .SYNOPSIS
        Return the first WORKING executable path for a tool, or $null.
    .DESCRIPTION
        fnm v26 can ship broken shims, so every candidate is probed with
        `--version` before being trusted. The fnm "default" alias is tried
        before PATH because it stays stable across shell restarts.
    .PARAMETER Name
        Executable name to resolve, e.g. 'pnpm.cmd' or 'node.exe'.
    #>
    param([Parameter(Mandatory)][string]$Name)

    $candidates = @(
        Join-Path -Path $env:APPDATA -ChildPath 'fnm', 'aliases', 'default', $Name
        (Get-Command $Name -ErrorAction SilentlyContinue).Source
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique

    foreach ($candidate in $candidates) {
        try {
            $null = & $candidate --version 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        } catch {
            Write-Verbose "Resolve-Executable: '$candidate' failed: $($_.Exception.Message)"
        }
    }
    return $null
}

function Resolve-Npm { Resolve-Executable -Name 'npm.cmd' }
function Resolve-Pnpm { Resolve-Executable -Name 'pnpm.cmd' }
function Resolve-NodeExe { Resolve-Executable -Name 'node.exe' }

# ---------------------------------------------------------------------------
# Port configuration
# ---------------------------------------------------------------------------

function Get-PortFromUrl {
    <#
    .SYNOPSIS
        Extract the port from a service URL, falling back to a default.
    .DESCRIPTION
        Replaces fragile `$url.Split(':')[-1]` parsing with [Uri] parsing so
        IPv6 hosts, trailing slashes, or path segments cannot corrupt it.
    #>
    param([string]$Url, [int]$Default)
    if ([string]::IsNullOrWhiteSpace($Url)) { return $Default }
    $uri = $null
    if ([uri]::TryCreate($Url, [UriKind]::Absolute, [ref]$uri) -and $uri.Port -gt 0) {
        return $uri.Port
    }
    return $Default
}

function Get-PortsConfig {
    <#
    .SYNOPSIS
        Load service ports from config/ports.json, falling back to defaults.
    .DESCRIPTION
        Falls back per key, so one missing/invalid entry no longer discards
        every other resolved port.
    .PARAMETER ProjectRoot
        Repo root directory.
    #>
    param([string]$ProjectRoot)

    if (-not $ProjectRoot) { throw 'Get-PortsConfig: -ProjectRoot is required' }

    $defaults = @{
        backend_port      = 8000
        frontend_port     = 5173
        comfyui_port      = 8188
        video_editor_port = 8080
        dashboard_port    = 3847
        go_dashboard_port = 3847
        go_media_port     = 3848
        go_worker_port    = 3849
        go_gateway_port   = 3850
        go_ports_port     = 3851
        atomic_chat_port  = 1337
        zonos3_port       = 8820
    }

    $portsFile = Join-Path $ProjectRoot 'config\ports.json'
    if (Test-Path -LiteralPath $portsFile) {
        try {
            $json = Get-Content -LiteralPath $portsFile -Raw | ConvertFrom-Json -AsHashtable
            return @{
                backend_port      = [int]($json['backend_port'] ?? $defaults.backend_port)
                frontend_port     = [int]($json['frontend_port'] ?? $defaults.frontend_port)
                comfyui_port      = [int]($json['comfyui_port'] ?? $defaults.comfyui_port)
                video_editor_port = [int]($json['video_editor_port'] ?? $defaults.video_editor_port)
                dashboard_port    = [int]($json['dashboard_port'] ?? $defaults.dashboard_port)
                go_dashboard_port = [int]($json['go_dashboard_port'] ?? $json['dashboard_port'] ?? $defaults.go_dashboard_port)
                go_media_port     = Get-PortFromUrl -Url $json['go_media_url'] -Default $defaults.go_media_port
                go_worker_port    = Get-PortFromUrl -Url $json['go_worker_url'] -Default $defaults.go_worker_port
                go_gateway_port   = Get-PortFromUrl -Url $json['go_gateway_url'] -Default $defaults.go_gateway_port
                go_ports_port     = Get-PortFromUrl -Url $json['go_ports_url'] -Default $defaults.go_ports_port
                atomic_chat_port  = Get-PortFromUrl -Url $json['atomic_chat_url'] -Default $defaults.atomic_chat_port
                zonos3_port       = [int]($json['zonos3_port'] ?? (Get-PortFromUrl -Url $json['zonos3_url'] -Default $defaults.zonos3_port))
            }
        } catch {
            Write-Warn "Failed to parse config/ports.json ($($_.Exception.Message)) - using defaults"
        }
    }
    return $defaults
}

function Sync-PortsConfigToFrontend {
    <#
    .SYNOPSIS
        Copy config/ports.json into the frontend's public config directory
        so the UI can read resolved ports at runtime.
    .PARAMETER ProjectRoot
        Repo root directory.
    .PARAMETER FrontendDir
        Absolute path to packages/frontend.
    #>
    param([string]$ProjectRoot, [string]$FrontendDir)
    $portsFile = Join-Path $ProjectRoot 'config\ports.json'
    if (Test-Path -LiteralPath $portsFile) {
        $publicConfig = Join-Path $FrontendDir 'public\config'
        New-Item -ItemType Directory -Force -Path $publicConfig | Out-Null
        Copy-Item -LiteralPath $portsFile -Destination (Join-Path $publicConfig 'ports.json') -Force
    }
}

# ---------------------------------------------------------------------------
# Port probing
# ---------------------------------------------------------------------------

function Get-ServicePortListeners {
    <#
    .SYNOPSIS
        TCP listeners on a port that can actually conflict with — or be —
        one of our services.
    .DESCRIPTION
        Our services bind loopback (127.0.0.1 / ::1). A listener on a
        *specific non-loopback* address — e.g. tailscaled holding the
        tailnet-side `tailscale serve` bind — cannot block a loopback
        bind, so it is NOT a conflict. Counting it produced two real
        bugs: the port-in-use check refused to start the backend while
        `tailscale serve` held 100.x:8004, and the stop path tried to
        kill tailscaled.exe. Wildcard binds (0.0.0.0 / ::) DO conflict
        with loopback and are included.
    .PARAMETER Port
        Local TCP port.
    #>
    param([Parameter(Mandatory)][int]$Port)
    $conflicting = @('127.0.0.1', '::1', '0.0.0.0', '::')
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $conflicting -contains $_.LocalAddress }
}

function Test-PortInUse {
    param([int]$Port)
    return [bool](Get-ServicePortListeners -Port $Port)
}

function Test-ServiceRunning {
    <#
    .SYNOPSIS
        Probe a local HTTP endpoint to verify a service is actually responding.
    .PARAMETER Port
        Local TCP port.
    .PARAMETER HealthPath
        HTTP path to request (default /api/health).
    .PARAMETER TimeoutSec
        Request timeout in seconds (default 2). Reduced from 6 because a
        hung service should fail fast, not block the whole startup chain.
    #>
    param([int]$Port, [string]$HealthPath = '/api/health', [int]$TimeoutSec = 2)
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$Port$HealthPath" -TimeoutSec $TimeoutSec -UseBasicParsing
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Stop-PortOwner {
    <#
    .SYNOPSIS
        Stop all processes listening on a given TCP port.
    .PARAMETER Port
        Local TCP port to free.
    .PARAMETER Service
        Human-readable service name for log messages.
    #>
    param([int]$Port, [string]$Service)
    $pids = Get-ServicePortListeners -Port $Port |
            Select-Object -ExpandProperty OwningProcess -Unique
    if ($pids) {
        Write-Warn "Port $Port busy - stopping stale $Service process(es): $($pids -join ', ')"
        $pids | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
        for ($i = 1; $i -le 3; $i++) {
            Start-Sleep -Seconds 1
            if (-not (Get-ServicePortListeners -Port $Port)) {
                Write-Ok "Port $Port freed after ${i}s"
                return
            }
        }
        Write-Warn "Port $Port still busy after 3s — service may fail to bind"
    }
}

function Get-PythonEnvConfig {
    <#
    .SYNOPSIS
        Parse the repo-root .python-env declaration (KEY=VALUE).
    .DESCRIPTION
        .python-env is the declared source of truth for which
        interpreter each tier uses (PYTHON_ENV, COMFYUI_ENV,
        TOOLS_ENV, FALLBACK_VENV). Until now every launcher
        hardcoded the same paths, so the file and reality could
        drift apart. Comments (#) and blank lines are skipped;
        surrounding quotes are stripped from values.
    .PARAMETER ProjectRoot
        Repo root directory (where .python-env lives).
    .OUTPUTS
        Hashtable of KEY -> VALUE (empty when the file is absent).
    #>
    param([Parameter(Mandatory)][string]$ProjectRoot)

    $cfg = @{}
    $file = Join-Path -Path $ProjectRoot -ChildPath '.python-env'
    if (-not (Test-Path -LiteralPath $file)) { return $cfg }
    foreach ($line in Get-Content -LiteralPath $file -ErrorAction SilentlyContinue) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
        $eq = $trimmed.IndexOf('=')
        if ($eq -le 0) { continue }
        $key = $trimmed.Substring(0, $eq).Trim()
        $val = $trimmed.Substring($eq + 1).Trim().Trim('"').Trim("'")
        if ($key) { $cfg[$key] = $val }
    }
    return $cfg
}

function Get-PythonEnvs {
    <#
    .SYNOPSIS
        Python environment paths for the studio, from .python-env.
    .OUTPUTS
        Hashtable with StudioPython, ComfyPython, ToolsPython,
        VenvPython keys.
    .NOTES
        .python-env (repo root) is the source of truth: it declares
        PYTHON_ENV, COMFYUI_ENV, TOOLS_ENV and FALLBACK_VENV. The
        hardcoded defaults below are only a fallback for a machine
        without the file, so the launchers and the declaration can
        never diverge. FALLBACK_VENV may be relative (resolved
        against the repo root) or absolute.
        Paths only: these say nothing about whether an env works.
        Use Resolve-BackendPython / Resolve-ComfyUIPython /
        Resolve-ToolsPython for a verified choice.
    #>
    $projectRoot = if ($ProjectRoot) { $ProjectRoot }
                   elseif ($Global:ProjectRoot) { $Global:ProjectRoot }
                   else { Split-Path -Parent $PSScriptRoot }
    $cfg = Get-PythonEnvConfig -ProjectRoot $projectRoot

    $studio = $cfg['PYTHON_ENV']
    if (-not $studio) { $studio = 'D:\py-envs\nma-studio-cuda\Scripts\python.exe' }
    $comfy = $cfg['COMFYUI_ENV']
    if (-not $comfy) { $comfy = 'D:\py-envs\comfyui-cuda\Scripts\python.exe' }
    $tools = $cfg['TOOLS_ENV']
    if (-not $tools) { $tools = 'D:\py-envs\studio-tools\Scripts\python.exe' }
    $venvRel = $cfg['FALLBACK_VENV']
    if (-not $venvRel) { $venvRel = 'venv\Scripts\python.exe' }
    $venv = if ([System.IO.Path]::IsPathRooted($venvRel)) { $venvRel }
            else { Join-Path -Path $projectRoot -ChildPath $venvRel }

    return @{
        StudioPython = $studio
        ComfyPython  = $comfy
        ToolsPython  = $tools
        VenvPython   = $venv
    }
}

function Test-PythonEnv {
    <#
    .SYNOPSIS
        True when a Python interpreter can actually run the backend.
    .DESCRIPTION
        Path existence says nothing about whether an env works: a
        half-upgraded venv still has Scripts\python.exe but imports
        nothing. Probe the backend's runtime imports instead — the
        same lesson run-gates.py applies to its interpreter choice.
        fastapi + uvicorn are the server; watchfiles is the dev
        reload wrapper the launchers use (`python -m watchfiles`).
    .PARAMETER Python
        Interpreter path (or bare command name resolved via PATH).
    #>
    param([Parameter(Mandatory)][string]$Python)

    if (-not $Python) { return $false }
    # A bare name (e.g. 'python') resolves through PATH; a path must exist.
    if ($Python -match '[\\/]' -and -not (Test-Path -LiteralPath $Python)) {
        return $false
    }
    # Version floor matches pyproject's requires-python (>=3.10). The
    # backend uses typing_extensions.override (core/logging_config.py),
    # NOT typing.override (3.12+) — probing for the latter rejects every
    # working 3.11 env on this machine.
    $null = & $Python -c "import sys, fastapi, uvicorn, watchfiles; assert sys.version_info >= (3, 10)" 2>$null
    return $LASTEXITCODE -eq 0
}

function Resolve-BackendPython {
    <#
    .SYNOPSIS
        First backend Python in the standard chain that actually works.
    .DESCRIPTION
        Walks Get-PythonEnvs' chain (studio > ComfyUI > project venv)
        and returns the first interpreter that passes Test-PythonEnv,
        warning about each broken one. If none pass, the first
        *existing* candidate is returned anyway so the caller fails
        with the service's own error instead of a misleading
        "no Python found"; $null only when no candidate exists at all.
    .OUTPUTS
        Interpreter path, or $null when no candidate exists.
    #>
    $cacheKey = 'backend'
    if ($script:PythonEnvCache.ContainsKey($cacheKey)) {
        return $script:PythonEnvCache[$cacheKey]
    }

    $envs = Get-PythonEnvs
    $chain = @($envs.StudioPython, $envs.ComfyPython, $envs.VenvPython)
    # Last resort: the PATH 'python' (e.g. C:\Python314) — the studio envs are
    # all 3.11 while the backend needs 3.12+, so without this the chain can
    # only ever return a broken interpreter.
    $pathPython = (Get-Command python -ErrorAction SilentlyContinue).Source
    if ($pathPython) { $chain += $pathPython }
    $chain = $chain | Select-Object -Unique
    $existing = @()
    foreach ($candidate in $chain) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        $existing += $candidate
        if (Test-PythonEnv -Python $candidate) {
            $script:PythonEnvCache[$cacheKey] = $candidate
            return $candidate
        }
        Write-Warn "$candidate exists but cannot import the backend runtime (fastapi/uvicorn/watchfiles) - skipping"
    }
    if ($existing.Count -gt 0) {
        $script:PythonEnvCache[$cacheKey] = $existing[0]
        return $existing[0]
    }
    return $null
}

function Test-ComfyUIEnv {
    <#
    .SYNOPSIS
        True when a Python interpreter can run the ComfyUI service.
    .DESCRIPTION
        ComfyUI's main.py hard-imports torch, so an env without it
        dies seconds into launch with a traceback far from the cause.
        Probe that import — the same lesson Test-PythonEnv applies to
        the backend runtime.
    .PARAMETER Python
        Interpreter path (or bare command name resolved via PATH).
    #>
    param([Parameter(Mandatory)][string]$Python)

    if (-not $Python) { return $false }
    # A bare name (e.g. 'python') resolves through PATH; a path must exist.
    if ($Python -match '[\\/]' -and -not (Test-Path -LiteralPath $Python)) {
        return $false
    }
    $null = & $Python -c "import torch" 2>$null
    return $LASTEXITCODE -eq 0
}

function Resolve-ComfyUIPython {
    <#
    .SYNOPSIS
        First ComfyUI Python in the chain that can actually run it.
    .DESCRIPTION
        Walks the ComfyUI env, then the studio env (both carry the
        same cu126 torch build), then the project venv, returning the
        first interpreter that passes Test-ComfyUIEnv and warning about
        each broken one. If none pass, the first *existing* candidate is
        returned so the service reports its own failure rather than a
        misleading "no Python found"; $null only when no candidate
        exists at all.
    .OUTPUTS
        Interpreter path, or $null when no candidate exists.
    #>
    $cacheKey = 'comfyui'
    if ($script:PythonEnvCache.ContainsKey($cacheKey)) {
        return $script:PythonEnvCache[$cacheKey]
    }

    $envs = Get-PythonEnvs
    $chain = @($envs.ComfyPython, $envs.StudioPython, $envs.VenvPython) |
             Select-Object -Unique
    $existing = @()
    foreach ($candidate in $chain) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        $existing += $candidate
        if (Test-ComfyUIEnv -Python $candidate) {
            $script:PythonEnvCache[$cacheKey] = $candidate
            return $candidate
        }
        Write-Warn "$candidate exists but cannot import torch - skipping"
    }
    if ($existing.Count -gt 0) {
        $script:PythonEnvCache[$cacheKey] = $existing[0]
        return $existing[0]
    }
    return $null
}

function Test-ToolsEnv {
    <#
    .SYNOPSIS
        True when a Python interpreter can run standalone tool scripts.
    .DESCRIPTION
        Standalone tools have heterogeneous imports (csv-only utilities,
        httpx/PIL clients, Blender's bpy), so no single dependency probe
        is honest for all of them. The floor is that the interpreter
        exists and starts; a tool's own imports then fail with their own
        error naming the missing module. check-env-health.ps1 reports
        per-dependency drift against tools/requirements-standalone.txt.
    .PARAMETER Python
        Interpreter path (or bare command name resolved via PATH).
    #>
    param([Parameter(Mandatory)][string]$Python)

    if (-not $Python) { return $false }
    # A bare name (e.g. 'python') resolves through PATH; a path must exist.
    if ($Python -match '[\\/]' -and -not (Test-Path -LiteralPath $Python)) {
        return $false
    }
    $null = & $Python -c "import sys" 2>$null
    return $LASTEXITCODE -eq 0
}

function Resolve-ToolsPython {
    <#
    .SYNOPSIS
        First Python in the standalone-tooling chain that starts.
    .DESCRIPTION
        Walks the tools env (.python-env TOOLS_ENV, the Python 3.14
        studio-tools venv), then the studio env (a superset of the
        pure-Python tooling deps), then the project venv, then python
        on PATH — returning the first interpreter that passes
        Test-ToolsEnv and warning about each broken one. A fallback
        below the tools env is reported loudly: it changes the
        interpreter version a tool runs under.
    .OUTPUTS
        Interpreter path, or $null when no candidate exists.
    #>
    $envs = Get-PythonEnvs
    $chain = @($envs.ToolsPython, $envs.StudioPython, $envs.VenvPython, 'python') |
             Select-Object -Unique
    $existing = @()
    foreach ($candidate in $chain) {
        if ($candidate -match '[\\/]' -and -not (Test-Path -LiteralPath $candidate)) { continue }
        $existing += $candidate
        if (Test-ToolsEnv -Python $candidate) {
            if ($candidate -ne $envs.ToolsPython) {
                Write-Warn "tools env unavailable - falling back to $candidate (tool runs under a different interpreter than TOOLS_ENV declares)"
            }
            return $candidate
        }
        Write-Warn "$candidate exists but does not start - skipping"
    }
    if ($existing.Count -gt 0) { return $existing[0] }
    return $null
}

function Get-BackendTarget {
    <#
    .SYNOPSIS
        Build the backend launch target string used by both
        manage-servers.ps1 and start-studio.ps1.
    .PARAMETER Python
        Python interpreter path.
    .PARAMETER Port
        Backend port (from Get-PortsConfig).
    #>
    param(
        [Parameter(Mandatory)][string]$Python,
        [Parameter(Mandatory)][int]$Port
    )
    $exe = $Python -replace '\\', '/'
    return '"' + ($exe + ' -m uvicorn app.main:app --host 127.0.0.1 --port ' + $Port) + '"'
}

# ---------------------------------------------------------------------------
# Process helpers
# ---------------------------------------------------------------------------

function Start-ProcessSafe {
    <#
    .SYNOPSIS
        Start a process and validate it launched successfully.
    .OUTPUTS
        The process object, or $null if it failed to start.
    .PARAMETER FilePath
        Executable to start.
    .PARAMETER ArgumentList
        Arguments to pass.
    .PARAMETER WorkingDirectory
        Working directory for the new process.
    .PARAMETER LogFile
        Standard output log path.
    .PARAMETER ErrorLog
        Standard error log path.
    .PARAMETER AppendLog
        Append to logs instead of overwriting.
    #>
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [string[]]$ArgumentList,
        [Parameter(Mandatory)][string]$WorkingDirectory,
        [Parameter(Mandatory)][string]$LogFile,
        [Parameter(Mandatory)][string]$ErrorLog,
        [switch]$AppendLog
    )
    try {
        $procArgs = @{
            FilePath       = $FilePath
            ArgumentList   = $ArgumentList
            WorkingDirectory = $WorkingDirectory
            WindowStyle    = 'Hidden'
            PassThru       = $true
        }
        if ($AppendLog) {
            $redirect = ">> `"$LogFile`" 2>> `"$ErrorLog`""
            $procArgs['FilePath'] = 'cmd.exe'
            $procArgs['ArgumentList'] = @('/c', "`"$FilePath`" $($ArgumentList -join ' ') $redirect")
        } else {
            $procArgs['RedirectStandardOutput'] = $LogFile
            $procArgs['RedirectStandardError']  = $ErrorLog
        }
        $proc = Start-Process @procArgs
        Start-Sleep -Milliseconds 200
        if ($proc.HasExited) {
            Write-Warn "Process exited immediately (code $($proc.ExitCode)) - check $ErrorLog"
            return $null
        }
        # Register the process for automatic tree cleanup on script exit.
        Register-StartedProcess -Process $proc -Service $null -ServiceName $null
        return $proc
    } catch {
        Write-Warn "Failed to start process: $_"
        return $null
    }
}

# ---------------------------------------------------------------------------
# Process tree cleanup & registry
# ---------------------------------------------------------------------------

# Script-level registry of processes started by this session.
# Each entry: @{ Name = <display>; ProcessId = <int>; StartTime = <datetime>;
#   Service = <config name or null>; ServiceName = <short name>; CommandLine = <string> }
$script:ProcessRegistry = @()

# Default max age for a process before it's considered "stale" (30 minutes).
$script:StaleProcessMaxAgeMinutes = 30

function Get-ProcessDescendants {
    <#
    .SYNOPSIS
        Recursively get all descendant processes of a given PID.
    .PARAMETER ProcessId
        The parent process ID.
    .PARAMETER AllProcesses
        Optional pre-fetched array of all processes (avoids repeated CIM calls).
    .OUTPUTS
        Array of process objects that are descendants (children, grandchildren, …).
    #>
    param(
        [Parameter(Mandatory)][int]$ProcessId,
        $AllProcesses = $null
    )
    if (-not $AllProcesses) {
        $AllProcesses = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    }
    $descendants = @()
    $frontier = @($ProcessId)
    while ($frontier.Count -gt 0) {
        $next = @()
        foreach ($parentPid in $frontier) {
            $kids = @($AllProcesses | Where-Object { $_.ParentProcessId -eq $parentPid })
            foreach ($k in $kids) {
                $descendants += $k
                $next += $k.ProcessId
            }
        }
        $frontier = $next
    }
    return $descendants
}

function Stop-ProcessTree {
    <#
    .SYNOPSIS
        Kill a process and all of its descendants (children, grandchildren, …).
    .DESCRIPTION
        Windows `Stop-Process` only kills the direct parent. For service
        launchers like `watchfiles` (which spawns uvicorn children) or
        `cmd.exe /c "pnpm run dev"` (which spawns npm and vite
        grandchildren), killing only the parent leaves orphaned child
        processes holding ports and consuming resources. This function
        walks the process tree bottom-up: kills descendants first, then
        the target, so nothing is left behind.
    .PARAMETER ProcessId
        The root process ID to kill.
    .PARAMETER Force
        Use -Force when calling Stop-Process.
    .PARAMETER TimeoutSec
        Seconds to wait for each process to exit before giving up (default 5).
    .OUTPUTS
        Number of processes killed.
    #>
    param(
        [Parameter(Mandatory)][int]$ProcessId,
        [switch]$Force,
        [int]$TimeoutSec = 5
    )
    $allProcs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    $target = $allProcs | Where-Object { $_.ProcessId -eq $ProcessId }
    if (-not $target) {
        Write-Verbose "Stop-ProcessTree: PID $ProcessId no longer exists"
        return 0
    }

    # Collect descendants (children first, so we kill bottom-up).
    $descendants = Get-ProcessDescendants -ProcessId $ProcessId -AllProcesses $allProcs

    $killed = 0
    # Kill descendants first (reverse order so deepest leaves go first).
    for ($i = $descendants.Count - 1; $i -ge 0; $i--) {
        $d = $descendants[$i]
        try {
            Stop-Process -Id $d.ProcessId -Force:$Force -ErrorAction SilentlyContinue
            $killed++
        } catch {
            Write-Verbose "Stop-ProcessTree: could not kill descendant $($d.ProcessId): $($_.Exception.Message)"
        }
    }

    # Now kill the target itself.
    try {
        Stop-Process -Id $ProcessId -Force:$Force -ErrorAction SilentlyContinue
        $killed++
    } catch {
        Write-Verbose "Stop-ProcessTree: could not kill target ${ProcessId}: $($_.Exception.Message)"
    }

    # Wait briefly for processes to actually exit.
    if ($killed -gt 0) {
        for ($i = 1; $i -le $TimeoutSec; $i++) {
            Start-Sleep -Seconds 1
            $stillAlive = $allProcs | Where-Object {
                $_.ProcessId -eq $ProcessId -or
                $descendants.ProcessId -contains $_.ProcessId
            }
            if (-not $stillAlive) { break }
        }
    }

    return $killed
}

function Register-StartedProcess {
    <#
    .SYNOPSIS
        Register a started process in the session-level registry for
        automatic tree cleanup on script exit.
    .PARAMETER Process
        The process object returned by Start-Process / Start-ProcessSafe.
    .PARAMETER Service
        Optional service config name (e.g. 'backend', 'frontend').
    .PARAMETER ServiceName
        Optional short display name (e.g. 'Backend', 'Frontend').
    #>
    param(
        [Parameter(Mandatory)][System.Diagnostics.Process]$Process,
        [string]$Service,
        [string]$ServiceName
    )
    if (-not $script:ProcessRegistry) { $script:ProcessRegistry = @() }
    $commandLine = $null
    try { $commandLine = $Process.CommandLine } catch { }
    $entry = @{
        Name          = if ($ServiceName) { $ServiceName } else { $Process.ProcessName }
        ProcessId     = $Process.Id
        StartTime     = $Process.StartTime
        Service       = $Service
        ServiceName   = $ServiceName
        CommandLine   = $commandLine
    }
    $script:ProcessRegistry += $entry
}

function Get-TrackedProcesses {
    <#
    .SYNOPSIS
        Return all tracked processes that are still running.
    .OUTPUTS
        Array of registry entry hashtables.
    #>
    $alive = @()
    foreach ($entry in $script:ProcessRegistry) {
        try {
            $proc = Get-Process -Id $entry.ProcessId -ErrorAction SilentlyContinue
            if ($proc) {
                $alive += $entry
            }
        } catch {
            # Process already gone — skip.
        }
    }
    return $alive
}

function Stop-TrackedProcess {
    <#
    .SYNOPSIS
        Stop a tracked process and its entire process tree.
    .PARAMETER ProcessId
        The PID of a registered process.
    #>
    param([Parameter(Mandatory)][int]$ProcessId)
    $entry = $script:ProcessRegistry | Where-Object { $_.ProcessId -eq $ProcessId }
    if (-not $entry) {
        Write-Warn "Stop-TrackedProcess: PID $ProcessId is not tracked"
        return $false
    }
    $killed = Stop-ProcessTree -ProcessId $ProcessId -Force
    # Remove from registry.
    $script:ProcessRegistry = @($script:ProcessRegistry | Where-Object { $_.ProcessId -ne $ProcessId })
    Write-Ok "Stopped $($entry.Name) (PID $ProcessId) and $killed descendant processes"
    return $true
}

function Stop-AllTrackedProcesses {
    <#
    .SYNOPSIS
        Stop all tracked processes and their trees.
    #>
    $count = 0
    # Iterate a copy so we can mutate the original.
    foreach ($entry in @($script:ProcessRegistry)) {
        if (Stop-TrackedProcess -ProcessId $entry.ProcessId) {
            $count++
        }
    }
    Write-Ok "Stopped $count tracked process(es) and their trees"
    return $count
}

function Test-StaleProcess {
    <#
    .SYNOPSIS
        Determine whether a process is "stale" — started by a previous
        session and no longer needed.
    .DESCRIPTION
        A process is considered stale if:
        - It's a python.exe or node.exe or cmd.exe
        - Its command line references project paths (packages\, ComfyUI)
        - It started more than StaleProcessMaxAgeMinutes ago
    .PARAMETER Process
        A process object (from Get-CimInstance or Get-Process).
    #>
    param([Parameter(Mandatory)]$Process)
    $cmd = if ($Process.CommandLine) { $Process.CommandLine } else { '' }

    # Only consider launcher/interpreter processes. Host-managed helpers
    # like uv/uvx-spawned MCP bridges must never be reaped: they hold no
    # port, match project markers through the shared conda env path, and
    # killing them breaks live agent sessions.
    $procName = ($Process.Name -replace '\.exe$', '').ToLower()
    $launcherNames = @('python', 'pythonw', 'node', 'cmd', 'pwsh', 'powershell')
    if ($launcherNames -notcontains $procName) { return $false }

    # Only consider processes that reference the studio project.
    $projectMarkers = @(
        'packages\backend', 'packages\frontend', 'packages\video-editor',
        'packages\\backend', 'packages\\frontend', 'packages\\video-editor',
        'ComfyUI'
    )
    $isProjectProcess = $false
    foreach ($marker in $projectMarkers) {
        if ($cmd -like "*$marker*") { $isProjectProcess = $true; break }
    }
    if (-not $isProjectProcess) { return $false }

    # Only consider old processes (not something we just started).
    $ageMinutes = [int]((Get-Date) - $Process.CreationDate).TotalMinutes
    if ($ageMinutes -lt $script:StaleProcessMaxAgeMinutes) { return $false }

    return $true
}

function Reap-StaleProcesses {
    <#
    .SYNOPSIS
        Kill processes left over from previous sessions that are still
        running on project ports or holding project paths.
    .DESCRIPTION
        Called at startup so stale watchfiles/uvicorn/vite/node processes
        from a crashed or improperly-stopped previous session don't block
        new service launches.
    .PARAMETER DryRun
        If set, only reports what would be killed without killing.
    .OUTPUTS
        Number of processes killed (or that would be killed in dry run).
    #>
    param([switch]$DryRun)
    $allProcs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    # A process that owns a listening TCP port is a live service, not an
    # orphan — age alone must not reap it (backend/ComfyUI run for days).
    # The check must walk UP the tree too: services launch under wrappers
    # (run-in-job.py, pwsh starters) that do not own the port themselves,
    # and reaping the wrapper kills the whole live service with it.
    $portOwners = @{}
    $procById = @{}
    foreach ($p in $allProcs) {
        $procById[[int]$p.ProcessId] = $p
    }
    foreach ($c in (Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue)) {
        if (-not $c.OwningProcess) { continue }
        # Mark the socket owner and every ancestor: killing any of them
        # takes the listening service down with it.
        $cur = [int]$c.OwningProcess
        $guard = 0
        while ($cur -and $guard -lt 32) {
            $portOwners[$cur] = $true
            $parent = $procById[$cur]
            if (-not $parent) { break }
            $cur = [int]$parent.ParentProcessId
            $guard++
        }
    }
    $stale = @()
    foreach ($p in $allProcs) {
        if ($portOwners.ContainsKey([int]$p.ProcessId)) { continue }
        if (Test-StaleProcess -Process $p) {
            $stale += $p
        }
    }

    if ($stale.Count -eq 0) {
        Write-Verbose "Reap-StaleProcesses: no stale processes found"
        return 0
    }

    $killed = 0
    foreach ($p in $stale) {
        $age = [int]((Get-Date) - $p.CreationDate).TotalMinutes
        if ($DryRun) {
            Write-Warn "Stale process (would kill): PID $($p.ProcessId) $($p.Name) started ${age}m ago — $($p.CommandLine)"
        } else {
            Write-Warn "Reaping stale process: PID $($p.ProcessId) $($p.Name) started ${age}m ago"
            $killed += Stop-ProcessTree -ProcessId $p.ProcessId -Force
        }
    }

    if (-not $DryRun) {
        Write-Ok "Reaped $killed stale process(es)"
    }
    return $killed
}

function Rotate-ServiceLog {
    <#
    .SYNOPSIS
        Rotate a service log aside before its next start, keeping the
        newest $Keep archives. Start-Process redirection truncates the
        log on spawn, which used to destroy the previous run's
        diagnostics (crash/OOM tracebacks included) at every restart.
        Best-effort: rotation failure warns but never blocks a start.
    .PARAMETER BasePath
        The live log path (e.g. output\logs\backend.log). Archives land
        beside it as "<name>.yyyyMMdd-HHmmss.bak".
    .PARAMETER Keep
        How many archives to retain (default 3, newest kept).
    #>
    param(
        [Parameter(Mandatory)][string]$BasePath,
        [int]$Keep = 3
    )
    try {
        if ((Test-Path -LiteralPath $BasePath) -and (Get-Item -LiteralPath $BasePath).Length -gt 0) {
            $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
            Move-Item -LiteralPath $BasePath -Destination "$BasePath.$stamp.bak" -Force -ErrorAction Stop
            Write-Host "  rotated $(Split-Path $BasePath -Leaf) -> $([System.IO.Path]::GetFileName($BasePath)).$stamp.bak" -ForegroundColor DarkGray
        }
        $dir = Split-Path $BasePath -Parent
        $leaf = Split-Path $BasePath -Leaf
        $archives = Get-ChildItem -LiteralPath $dir -Filter "$leaf.*.bak" -ErrorAction Stop |
            Sort-Object LastWriteTime -Descending
        $archives | Select-Object -Skip $Keep | Remove-Item -Force -ErrorAction Stop
    } catch {
        Write-Warn "log rotation failed for $BasePath : $($_.Exception.Message)"
    }
}

function Cleanup-OldLogs {
    <#
    .SYNOPSIS
        Remove aged or empty log artifacts from output\logs so log clutter
        does not grow unboundedly across restarts. Best-effort: failures
        warn but never block a start.
    .PARAMETER LogDir
        Directory containing service logs (default output\logs).
    .PARAMETER MaxAgeDays
        Delete .bak, .startup.log, .stop.log, .health.log files older than
        this many days (default 7).
    .PARAMETER MaxNumberedRotations
        Keep this many numbered rotations (.log.1, .log.2...) per basename;
        delete older ones (default 3).
    #>
    param(
        [Parameter(Mandatory)][string]$LogDir,
        [int]$MaxAgeDays = 7,
        [int]$MaxNumberedRotations = 3
    )
    $cutoff = (Get-Date).AddDays(-$MaxAgeDays)
    $deleted = 0
    try {
        # 1. Delete aged dated backups (*.yyyyMMdd-HHmmss.bak)
        Get-ChildItem -LiteralPath $LogDir -Filter '*.*.bak' |
            Where-Object { $_.Name -match '\.\d{8}-\d{6}\.bak$' -and $_.LastWriteTime -lt $cutoff } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; $deleted++ }

        # 2. Delete aged .startup.log, .stop.log, .health.log files
        Get-ChildItem -LiteralPath $LogDir |
            Where-Object { $_.Extension -eq '.log' -and $_.Name -match '\.(startup|stop|health)\.log$' -and $_.LastWriteTime -lt $cutoff } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; $deleted++ }

        # 3. Delete empty .err.log files (0 bytes - nothing useful was ever written)
        Get-ChildItem -LiteralPath $LogDir -Filter '*.err.log' |
            Where-Object { $_.Length -eq 0 } |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; $deleted++ }

        # 4. Delete old numbered rotations beyond MaxNumberedRotations per basename
        Get-ChildItem -LiteralPath $LogDir |
            Where-Object { $_.Name -match '\.\d+\.log$' } |
            Group-Object { $_.Name -replace '\.\d+$', '' } |
            ForEach-Object {
                $_.Group | Sort-Object LastWriteTime -Descending |
                    Select-Object -Skip $MaxNumberedRotations |
                    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; $deleted++ }
            }

        if ($deleted -gt 0) {
            Write-Host "  log cleanup: removed $deleted aged/empty log file(s)" -ForegroundColor DarkGray
        }
    } catch {
        Write-Warn "log cleanup failed: $($_.Exception.Message)"
    }
}

function Write-ServiceLogLine {
    <#
    .SYNOPSIS
        Append one timestamped manage-servers line to a service log file,
        so startup timing/failures are visible in output\logs alongside
        the service's own output, not only on the manage-servers
        console. Callers pass the service's *.startup.log sibling: the
        service log itself is held by the service's Start-Process
        redirection/logging handles during startup and refuses
        concurrent appends then (measured 2026-12-10), while the
        sibling is uncontended. Best-effort regardless: retry briefly
        on sharing violations and never fail the caller.
    .PARAMETER LogFile
        Path to the service log file to append to.
    .PARAMETER Message
        Line content (timestamp and [manage-servers] prefix added here).
    #>
    param(
        [Parameter(Mandatory)][string]$LogFile,
        [Parameter(Mandatory)][string]$Message
    )
    $line = "[manage-servers] $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    # The service's redirect handle can deny concurrent writers around
    # spawn/bind (observed: appends at bind moment failed while steady-
    # state appends succeed), so retry across a few seconds, still
    # best-effort - a missed mirror line must never fail a start.
    for ($attempt = 1; $attempt -le 20; $attempt++) {
        try {
            Add-Content -LiteralPath $LogFile -Value $line -Encoding utf8 -ErrorAction Stop
            return
        } catch {
            if ($attempt -lt 20) { Start-Sleep -Milliseconds 500 }
        }
    }
}

function Wait-ForPort {
    <#
    .SYNOPSIS
        Wait until a TCP port enters LISTEN state, or the process that
        should open it exits. There is deliberately no artificial
        deadline: readiness is the signal. Measured cold starts range
        from seconds to ~4 minutes (ComfyUI), so any fixed cap either
        false-fails a healthy slow start or waits out the full window
        after an instant crash. With -ProcessId, process exit fails
        the wait immediately; the wait otherwise ends only when the
        port opens.
    .OUTPUTS
        $true when the port opens, $false when the process exits first.
    .PARAMETER Port
        Local TCP port.
    .PARAMETER Name
        Service name for log messages.
    .PARAMETER ProcessId
        Optional PID of the spawned service process to watch for exit.
    .PARAMETER LogFile
        Optional service log file; the outcome line (listening/exited,
        with waited seconds) is mirrored there via Write-ServiceLogLine.
        Progress ticks stay console-only.
    #>
    param(
        [Parameter(Mandatory)][int]$Port,
        [Parameter(Mandatory)][string]$Name,
        [int]$ProcessId = 0,
        [string]$LogFile = ''
    )
    $waited = 0
    while ($true) {
        if (Get-ServicePortListeners -Port $Port) {
            Write-Ok "$Name listening on port $Port (waited ${waited}s)"
            if ($LogFile) { Write-ServiceLogLine -LogFile $LogFile -Message "$Name listening on port $Port (waited ${waited}s)" }
            return $true
        }
        if ($ProcessId -gt 0 -and -not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
            Write-Warn "$Name process $ProcessId exited before opening port $Port (waited ${waited}s; check logs in output\logs)"
            if ($LogFile) { Write-ServiceLogLine -LogFile $LogFile -Message "$Name process $ProcessId exited before opening port $Port (waited ${waited}s)" }
            return $false
        }
        # Progress every 15s so a slow cold boot doesn't look like a hang.
        if ($waited -gt 0 -and $waited % 15 -eq 0) {
            Write-Host "  ... still waiting for $Name on port $Port (${waited}s)" -ForegroundColor DarkGray
        }
        Start-Sleep -Seconds 1
        $waited++
    }
}

function Get-LogTail {
    <#
    .SYNOPSIS
        Print the last N lines of a log file for diagnostics.
    .PARAMETER LogFile
        Path to the log file.
    .PARAMETER Lines
        Number of lines to show (default 10).
    #>
    param(
        [Parameter(Mandatory)][string]$LogFile,
        [int]$Lines = 10
    )
    if (Test-Path -LiteralPath $LogFile) {
        $content = Get-Content -LiteralPath $LogFile -Tail $Lines -ErrorAction SilentlyContinue
        if ($content) {
            Write-Host "  --- Last $Lines lines of $LogFile ---" -ForegroundColor DarkGray
            $content | ForEach-Object { Write-Host "  $_" -ForegroundColor DarkGray }
        }
    }
}

function Test-ListenerTreeMatches {
    <#
    .SYNOPSIS
        True when any conflicting listener's process ancestry matches a
        regex against the process command lines (e.g. 'watchfiles|run-in-job').
    .DESCRIPTION
        Walks each listener's OwningProcess parent chain via CIM, the same
        technique Get-BackendReloadState uses in manage-servers.ps1. A proxy
        listener (tailscaled for tailscale serve) has no such ancestor, so it
        correctly fails the match.
    #>
    param(
        [Parameter(Mandatory)]$Listeners,
        [Parameter(Mandatory)][string]$Pattern
    )
    $procs = @{}
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        ForEach-Object { $procs[[int]$_.ProcessId] = $_ }
    foreach ($l in $Listeners) {
        $current = [int]$l.OwningProcess
        $depth = 0
        while ($procs.ContainsKey($current) -and $depth -lt 8) {
            $proc = $procs[$current]
            if ($proc.CommandLine -match $Pattern) { return $true }
            $current = [int]$proc.ParentProcessId
            $depth++
        }
    }
    return $false
}

function Test-ServicePort {
    <#
    .SYNOPSIS
        Check whether a service is already running on a given port.
    .DESCRIPTION
        Returns a hashtable with Running, State, Port, and optional Note keys.
        Consumed by manage-servers.ps1 and start-studio.ps1.

        State is one of:
          'running'             - health probe answers AND (no ManagedPattern
                                  given, or a listener's process tree matches it)
          'serving-unmanaged'   - health probe answers but no conflicting
                                  listener exists, or the listener is not a
                                  recognized managed process. STOPPED must be
                                  impossible while the health endpoint returns
                                  200 — this state exists so a foreign or
                                  hand-started server can never again hide
                                  behind a STOPPED report.
          'stopped'             - nothing answers (a bound-but-dead port lands
                                  here with Note 'Port bound but service not
                                  responding').
    .PARAMETER Port
        Local TCP port.
    .PARAMETER HealthPath
        HTTP path to probe (default /api/health).
    .PARAMETER ManagedPattern
        Optional regex matched against the command lines in each conflicting
        listener's process ancestry. When given, health+listener only counts
        as 'running' if some listener's tree matches (e.g. the backend's
        watchfiles/run-in-job launcher markers).
    #>
    param(
        [Parameter(Mandatory)][int]$Port,
        [string]$HealthPath = '/api/health',
        [string]$ManagedPattern,
        [int]$TimeoutSec = 2
    )
    # Probe health first: a 200 must never be reported as STOPPED, even when
    # the listener filter discards every bind (proxy-only tailscale serve,
    # filtered addresses, mid-reload socket gaps).
    $healthOk = Test-ServiceRunning -Port $Port -HealthPath $HealthPath -TimeoutSec $TimeoutSec
    $listening = @(Get-ServicePortListeners -Port $Port)
    if ($healthOk) {
        if (-not $listening) {
            return @{ Running = $false; State = 'serving-unmanaged'; Port = $Port; Note = 'Health endpoint answers but no conflicting local listener was found' }
        }
        if ($ManagedPattern -and -not (Test-ListenerTreeMatches -Listeners $listening -Pattern $ManagedPattern)) {
            return @{ Running = $false; State = 'serving-unmanaged'; Port = $Port; Note = 'Health endpoint answers but the listener is not a recognized managed process' }
        }
        return @{ Running = $true; State = 'running'; Port = $Port }
    }
    if ($listening) {
        return @{ Running = $false; State = 'stopped'; Port = $Port; Note = 'Port bound but service not responding' }
    }
    return @{ Running = $false; State = 'stopped'; Port = $Port }
}

# ---------------------------------------------------------------------------
# Console output helpers
# ---------------------------------------------------------------------------

function Write-Step { param([string]$msg) Write-Host "`n[$msg]" -ForegroundColor Cyan }
function Write-Ok   { param([string]$msg) Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn { param([string]$msg) Write-Host "  [!!] $msg" -ForegroundColor Yellow }
function Write-Err  { param([string]$msg) Write-Host "  [ERR] $msg" -ForegroundColor Red }
