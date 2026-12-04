#!/usr/bin/env pwsh
# =============================================================================
# tools/reapply-comfyui-customs.ps1
#
# Re-applies local custom patches to ComfyUI after an upstream update.
#
# ComfyUI is tracked as a git repo. Running `git pull` (or the backend's
# /api/services/comfyui/update) will overwrite tracked files with upstream
# versions. This script re-applies the local customizations that must be
# preserved for this workstation:
#
#   1. requirements.txt — Pascal-safe PyTorch pins for GTX 1070 Ti (sm_61)
#   2. app/logger.py — local logging patch (pageout_callback support)
#   3. models_manifest.json — restored manifest
#
# Usage:
#   pwsh -File tools/reapply-comfyui-customs.ps1
#
# Run this AFTER `git pull` in the ComfyUI directory, BEFORE starting ComfyUI.
# =============================================================================

[CmdletBinding()]
param(
    [string]$ComfyUIRoot = "D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI",
    [switch]$DryRun,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$script:ChangesMade = @()

function Write-Change {
    param([string]$File, [string]$Action, [string]$Detail)
    $script:ChangesMade += [PSCustomObject]@{ File = $File; Action = $Action; Detail = $Detail }
    if ($DryRun) {
        Write-Host "[DRY-RUN] Would ${Action}: $File ($Detail)" -ForegroundColor Yellow
    } else {
        Write-Host "  ${Action}: $File ($Detail)" -ForegroundColor Green
    }
}

function Backup-File {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $backupDir = Join-Path $ComfyUIRoot ".comfyui-customs-backups"
    $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $backupFile = Join-Path $backupDir "$(Split-Path $Path -Leaf).$timestamp.bak"
    if (-not (Test-Path -LiteralPath $backupDir)) {
        New-Item -ItemType Directory -Path $backupDir | Out-Null
    }
    Copy-Item -LiteralPath $Path -Destination $backupFile -Force
    return $backupFile
}

# ---------------------------------------------------------------------------
# 1. requirements.txt — Pascal-safe PyTorch pins for GTX 1070 Ti
# ---------------------------------------------------------------------------
function Protect-RequirementsTxt {
    $reqPath = Join-Path $ComfyUIRoot "requirements.txt"
    if (-not (Test-Path -LiteralPath $reqPath)) {
        Write-Host "  SKIP: requirements.txt not found" -ForegroundColor Red
        return
    }

    $content = Get-Content -LiteralPath $reqPath -Raw
    $originalContent = $content
    $modified = $false

    # Ensure --extra-index-url for cu126 is present at the top
    if ($content -notmatch "^--extra-index-url https://download.pytorch.org/whl/cu126") {
        $content = "--extra-index-url https://download.pytorch.org/whl/cu126`n" + $content
        $modified = $true
    }

    # Ensure Pascal-safe torch pins are present.
    # Check for each pinned torch package individually so we don't
    # duplicate comment headers that upstream may already preserve.
    $torchPackages = @{
        "torch"      = "2.14.0+cu126"
        "torchaudio" = "2.11.0+cu126"
        "torchvision" = "0.29.0+cu126"
        "torchsde"   = "0.2.6"
    }

    $allTorchPinned = $true
    $reqLines = $content -split "`n"
    foreach ($pkg in $torchPackages.Keys) {
        $expectedVersion = $torchPackages[$pkg]
        $expectedLine = "${pkg}==${expectedVersion}"
        $found = $false
        foreach ($line in $reqLines) {
            if ($line -eq $expectedLine) {
                $found = $true
                break
            }
        }
        if (-not $found) {
            $allTorchPinned = $false
        }
    }

    if (-not $allTorchPinned) {
        # Any torch package is not pinned correctly — add the full Pascal-safe block
        $torchBlock = @"

# PyTorch stack — Pascal-safe cu126 builds (sm_61)
# torch 2.14.0+cu126 is the last prebuilt wheel with sm_61 kernels.
# Do NOT upgrade beyond 2.14 unless building from source with TORCH_CUDA_ARCH_LIST="6.1".
torch==2.14.0+cu126
torchaudio==2.11.0+cu126
torchvision==0.29.0+cu126
torchsde==0.2.6
"@
        # Insert after the --extra-index-url line or at the top
        $lines = $content -split "`n"
        $insertIndex = -1
        for ($i = 0; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -eq "--extra-index-url https://download.pytorch.org/whl/cu126") {
                $insertIndex = $i + 1
                break
            }
        }
        if ($insertIndex -ge 0) {
            $lines = $lines[0..($insertIndex-1)] + ($torchBlock -split "`n") + $lines[$insertIndex..($lines.Count-1)]
        } else {
            $lines = ($torchBlock -split "`n") + $lines
        }
        $content = $lines -join "`n"
        $modified = $true
    }

    # Remove any unpinned torch lines that upstream may have inserted
    $lines = $content -split "`n"
    $newLines = @()
    foreach ($line in $lines) {
        # Skip unpinned torch/torchaudio/torchvision/torchsde lines
        if ($line -match "^torch[`s]*$" -or $line -match "^torch " -or `
            $line -match "^torchaudio[`s]*$" -or $line -match "^torchaudio " -or `
            $line -match "^torchvision[`s]*$" -or $line -match "^torchvision " -or `
            $line -match "^torchsde[`s]*$" -or $line -match "^torchsde ") {
            $modified = $true
            continue
        }
        $newLines += $line
    }
    $content = $newLines -join "`n"

    if ($content -ne $originalContent) {
        $modified = $true
    }

    if ($modified -or $Force) {
        if (-not $DryRun) {
            $bak = Backup-File $reqPath
            Set-Content -LiteralPath $reqPath -Value $content -Encoding UTF8
        }
        Write-Change $reqPath "protected" "Pascal-safe PyTorch pins preserved"
    } else {
        Write-Host "  OK: requirements.txt already protected" -ForegroundColor Cyan
    }
}

# ---------------------------------------------------------------------------
# 2. app/logger.py — local logging patch (pageout_callback support)
# ---------------------------------------------------------------------------
function Protect-AppLoggerPy {
    $loggerPath = Join-Path $ComfyUIRoot "app/logger.py"
    if (-not (Test-Path -LiteralPath $loggerPath)) {
        Write-Host "  SKIP: app/logger.py not found" -ForegroundColor Red
        return
    }

    $content = Get-Content -LiteralPath $loggerPath -Raw
    $originalContent = $content
    $modified = $false

    # Check if our custom patch is already present
    if ($content -notmatch "pageout_callback") {
        # Add the patch: make ModelVBAR.__init__ accept pageout_callback kwarg
        $patch = @"

# --- NMA custom patch: ModelVBAR pageout_callback support ---
_original_model_vbar_init = None
def _patch_comfy_aimdo_model_vbar():
    global _original_model_vbar_init
    try:
        import comfy_aimdo.model_vbar as _mv
        if _mv.ModelVBAR.__init__ is not _original_model_vbar_init:
            _original_model_vbar_init = _mv.ModelVBAR.__init__
            def _patched_init(self, *args, pageout_callback=None, **kwargs):
                return _original_model_vbar_init(self, *args, **kwargs)
            _mv.ModelVBAR.__init__ = _patched_init
    except Exception:
        pass
_patch_comfy_aimdo_model_vbar()
# --- end NMA custom patch ---
"@

        # Insert after the imports section (after "import sys" line)
        $lines = $content -split "`n"
        $insertIndex = -1
        for ($i = 0; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -match "^import sys") {
                $insertIndex = $i + 1
                break
            }
        }
        if ($insertIndex -ge 0) {
            $patchLines = $patch -split "`n"
            $lines = $lines[0..($insertIndex-1)] + @("") + $patchLines + $lines[$insertIndex..($lines.Count-1)]
            $content = $lines -join "`n"
        }
    }

    # Only report as modified if content actually changed
    if ($content -ne $originalContent) {
        $modified = $true
    }

    if ($modified -or $Force) {
        if (-not $DryRun) {
            $bak = Backup-File $loggerPath
            Set-Content -LiteralPath $loggerPath -Value $content -Encoding UTF8
        }
        Write-Change $loggerPath "protected" "pageout_callback patch applied"
    } else {
        Write-Host "  OK: app/logger.py already protected" -ForegroundColor Cyan
    }
}

# ---------------------------------------------------------------------------
# 3. models_manifest.json — restored manifest
# ---------------------------------------------------------------------------
function Protect-ModelsManifest {
    $manifestPath = Join-Path $ComfyUIRoot "models_manifest.json"
    $manifestTemplate = Join-Path $PSScriptRoot "models_manifest.template.json"

    # If the manifest doesn't exist, restore it from our template
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        if (Test-Path -LiteralPath $manifestTemplate) {
            if (-not $DryRun) {
                $bak = Backup-File $manifestPath
                Copy-Item -LiteralPath $manifestTemplate -Destination $manifestPath -Force
            }
            Write-Change $manifestPath "restored" "from template"
        } else {
            Write-Host "  WARN: models_manifest.json missing and no template available" -ForegroundColor Red
        }
        return
    }

    # If it exists, validate it's valid JSON
    try {
        Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json | Out-Null
        Write-Host "  OK: models_manifest.json valid JSON" -ForegroundColor Cyan
    } catch {
        if (Test-Path -LiteralPath $manifestTemplate) {
            if (-not $DryRun) {
                $bak = Backup-File $manifestPath
                Copy-Item -LiteralPath $manifestTemplate -Destination $manifestPath -Force
            }
            Write-Change $manifestPath "restored" "from template (invalid JSON)"
        } else {
            Write-Host "  WARN: models_manifest.json is invalid JSON and no template available" -ForegroundColor Red
        }
    }
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
Write-Host "=== ComfyUI Customs Protection ===" -ForegroundColor Cyan
Write-Host "ComfyUI root: $ComfyUIRoot"
if ($DryRun) { Write-Host "DRY-RUN mode — no files will be modified" -ForegroundColor Yellow }
Write-Host ""

# Verify ComfyUI root exists
if (-not (Test-Path -LiteralPath $ComfyUIRoot)) {
    Write-Error "ComfyUI root not found: $ComfyUIRoot"
}

# Check git status
$gitStatus = & git -C $ComfyUIRoot status --porcelain 2>$null
if ($gitStatus) {
    Write-Host "WARNING: Working tree has uncommitted changes:" -ForegroundColor Red
    $gitStatus | ForEach-Object { Write-Host "  $_" }
    if (-not $Force) {
        Write-Host "Commit or stash changes before running this script." -ForegroundColor Red
        exit 1
    }
}

# Run protections
Protect-RequirementsTxt
Protect-AppLoggerPy
Protect-ModelsManifest

Write-Host ""
if ($script:ChangesMade.Count -gt 0) {
    Write-Host "=== Protection complete: $($script:ChangesMade.Count) file(s) modified ===" -ForegroundColor Green
    $script:ChangesMade | ForEach-Object { Write-Host "  $($_.Action): $($_.File)" }
} else {
    Write-Host "=== All files already protected — no changes needed ===" -ForegroundColor Green
}

if ($DryRun) {
    Write-Host ""
    Write-Host "This was a dry-run. Re-run without -DryRun to apply changes." -ForegroundColor Yellow
}
