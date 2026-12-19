"""
Resource monitoring and warning system.
Monitors VRAM, system memory, and disk usage, broadcasting warnings via SSE.
"""

import asyncio
import json
import logging
import operator
import re
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, ClassVar

import psutil

from ..core.event_bus import ResourceEventData, event_bus
from ..core.gpu import (
    classify_workload,
    merge_telemetry_processes,
    parse_smi_power,
    trim_cmdline_for_display,
)
from ..queue.manager import queue_manager
from ..sse.handler import sse_manager

logger = logging.getLogger(__name__)

_GPU_ENGINE_PID_RE = re.compile(r"pid_(\d+)")


def _power_from_nvidia_smi() -> tuple[float | None, float | None]:
    """Board power (draw, limit) in watts via nvidia-smi.

    Fallback for hosts where NVML power reads fail (T-PLT-95): WDDM
    consumer drivers commonly reject nvmlDeviceGetPowerUsage while
    nvidia-smi still reports the draw. Returns (None, None) when the
    tool is missing, errors, or reports [N/A]. One short-timeout
    subprocess per call; callers invoke it only when the primary
    source came back without a power figure, never on a hot path.
    """
    try:
        import shutil
        import subprocess

        exe = shutil.which("nvidia-smi")
        if not exe:
            return None, None
        out = subprocess.run(
            [
                exe,
                "--query-gpu=power.draw,power.limit",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if out.returncode != 0:
            return None, None
        return parse_smi_power(out.stdout)
    except Exception:
        return None, None


def _nvml_power_watts(handle: Any) -> tuple[float | None, float | None]:
    """(draw, limit) watts for an NVML device handle.

    Reads NVML first; when NVML reports no power figure (WDDM consumer
    drivers reject nvmlDeviceGetPowerUsage), falls back to nvidia-smi
    for whichever field is still unknown (T-PLT-95). Returns
    (None, None) when neither source has data.
    """
    import pynvml

    power_w = power_limit_w = None
    try:
        power_w = round(pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0, 1)
        power_limit_w = round(pynvml.nvmlDeviceGetPowerManagementLimit(handle) / 1000.0, 1)
    except pynvml.NVMLError:
        pass
    if power_w is None:
        smi_draw, smi_limit = _power_from_nvidia_smi()
        power_w = smi_draw
        if power_limit_w is None:
            power_limit_w = smi_limit
    return power_w, power_limit_w


def _process_cmdline(pid: int | None) -> str | None:
    """Best-effort command line for a PID via psutil; None when unreadable."""
    if not pid:
        return None
    try:
        return " ".join(psutil.Process(pid).cmdline())
    except Exception:
        return None


class ResourceType(StrEnum):
    """Types of resources to monitor"""

    MEMORY = "memory"
    VRAM = "vram"
    DISK = "disk"


class WarningLevel(StrEnum):
    """Severity levels for resource warnings"""

    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class ResourceThresholds:
    """Thresholds for resource warnings"""

    # Memory thresholds (percentage)
    memory_warning: float = 80.0
    memory_critical: float = 90.0

    # Disk thresholds (percentage)
    disk_warning: float = 85.0
    disk_critical: float = 95.0
    # Hysteresis band (percentage points): once the disk warns, its
    # episode ends only when usage falls this far below the warning
    # line, so a drive hovering at the line cannot reset the episode
    # (and its broadcast budget) by dipping under it for one check.
    disk_hysteresis: float = 3.0

    # VRAM thresholds (percentage) - for GTX 1070 Ti with 8GB
    # High VRAM usage alone is often just desktop compositor + driver caching;
    # warn on usage level but only raise critical when usage is extreme AND
    # the GPU is actually under heavy compute load.
    vram_warning: float = 92.0
    vram_critical: float = 98.0

    # GPU compute utilization (%) that must accompany high VRAM for a
    # critical VRAM warning (avoids false positives from idle desktop GPU).
    vram_critical_utilization: float = 70.0

    # GPU temperature (C) at which VRAM warning is escalated to critical
    vram_critical_temperature: float = 85.0


class ResourceMonitor:
    """
    Monitors system resources and broadcasts warnings via SSE.
    Implements system.resource_warning per Guidelines.md section 3.2.
    """

    def __init__(
        self,
        thresholds: ResourceThresholds | None = None,
        state_path: Path | None = None,
    ):
        self.thresholds = thresholds or ResourceThresholds()
        # Disk alerts run their own policy (owner rule, 2026-12-16): at
        # most one broadcast per hour, with the last broadcast time and
        # level persisted so a backend restart does not hand back a
        # fresh allowance. A rise to CRITICAL is new information and
        # breaks the cap once; the hour restarts from that broadcast.
        # state_path=None keeps the state in memory only (tests and
        # ad-hoc monitors); the app singleton passes the real path.
        self._disk_state_path = state_path
        self._disk_hourly_cap_seconds = 3600.0
        self._disk_last_broadcast_at = 0.0
        self._disk_last_level: WarningLevel | None = None
        self._disk_episode_active = False
        self._load_disk_state()
        self._last_warnings: dict[ResourceType, WarningLevel] = {}
        self._last_broadcast_time: dict[ResourceType, float] = {}
        # Owner rule (2026-12-08): while a resource sits above its
        # threshold, at most one notification per resource per 5 minutes,
        # level changes included. Alerting again sooner is noise.
        self._broadcast_interval_seconds = 300.0
        # Per-episode broadcast cap: a persistent non-critical warning emits
        # at most this many notifications, then stays silent until the
        # resource recovers and warns again. CRITICAL is exempt - it keeps
        # the 60s repeat cadence.
        self._broadcast_counts: dict[ResourceType, int] = {}
        self._max_broadcasts_per_episode = 2
        # Auto-cleanup (gc, torch cache purge, Ollama model unload) runs at
        # most once per cooldown. Without it, a machine sitting at 90%+ RAM
        # evicts every Ollama model every 30s cycle - vision/chat requests
        # then spend their whole budget reloading a multi-GB model and can
        # be evicted mid-inference, which shows up as empty responses.
        self._last_auto_cleanup_at = 0.0
        self._cleanup_cooldown_seconds = 300.0
        # VRAM-critical cleanup gets its own cooldown clock: a RAM cleanup
        # firing minutes earlier must not leave a critical VRAM state
        # unaddressed for the rest of the window.
        self._last_vram_cleanup_at = 0.0
        self._gpustat_available = False
        self._nvml_available = False
        self._win32pdh_available: bool | None = None  # cached availability probe

        # Time-bounded caches so the Health page and resource monitor don't
        # reprobe GPU/Ollama on every poll. GPU state and Ollama residency
        # change only when the user installs/uninstalls a model or driver.
        self._gpu_snapshot_cache: tuple[float, dict[str, Any] | None] | None = None
        self._ollama_resident_cache: tuple[float, list[dict[str, Any]] | None] | None = None
        self._gpu_snapshot_ttl_seconds: float = 60.0
        self._ollama_resident_ttl_seconds: float = 60.0

        # Try to import GPU monitoring libraries
        self._init_gpu_monitoring()

    def _init_gpu_monitoring(self):
        """Initialize GPU monitoring if libraries are available"""
        # Try gpustat first (easier to use)
        try:
            import gpustat  # noqa: F401  # availability probe, not used directly

            self._gpustat_available = True
            logger.info("GPU monitoring enabled via gpustat")
        except ImportError:
            pass

        # Always initialize NVML as fallback/for snapshots (even if gpustat available)
        try:
            import pynvml

            pynvml.nvmlInit()
            self._nvml_available = True
            if not self._gpustat_available:
                logger.info("GPU monitoring enabled via pynvml")
        except Exception as e:
            if not self._gpustat_available:
                logger.warning(f"GPU monitoring not available: {e}")

    async def check_memory(self) -> dict[str, Any] | None:
        """Check system memory usage"""
        mem = psutil.virtual_memory()

        if mem.percent >= self.thresholds.memory_critical:
            return {
                "type": ResourceType.MEMORY,
                "level": WarningLevel.CRITICAL,
                "message": f"System memory critical: {mem.percent:.1f}% used",
                "current_value": mem.percent,
                "threshold": self.thresholds.memory_critical,
                "unit": "percent",
            }
        elif mem.percent >= self.thresholds.memory_warning:
            return {
                "type": ResourceType.MEMORY,
                "level": WarningLevel.WARNING,
                "message": f"System memory high: {mem.percent:.1f}% used",
                "current_value": mem.percent,
                "threshold": self.thresholds.memory_warning,
                "unit": "percent",
            }
        return None

    def _load_disk_state(self) -> None:
        """Load the persisted disk-alert state, if a state path is set.

        A missing or corrupt file means no recent alert is on record,
        which is the safe default: the next genuine warning may fire.
        """
        if self._disk_state_path is None:
            return
        try:
            data = json.loads(self._disk_state_path.read_text(encoding="utf-8"))
            self._disk_last_broadcast_at = float(data.get("last_broadcast_at", 0.0))
            level = data.get("last_level")
            self._disk_last_level = WarningLevel(level) if level else None
        except Exception:
            pass

    def _save_disk_state(self) -> None:
        """Persist the disk-alert state (temp file + rename, so a crash
        mid-write cannot leave a torn file behind)."""
        if self._disk_state_path is None:
            return
        try:
            self._disk_state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {
                    "last_broadcast_at": self._disk_last_broadcast_at,
                    "last_level": self._disk_last_level.value if self._disk_last_level else None,
                }
            )
            tmp = self._disk_state_path.with_suffix(".tmp")
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(self._disk_state_path)
        except Exception as e:
            logger.warning(f"Failed to persist disk alert state: {e}")

    async def _emit_warning(self, warning: dict[str, Any]) -> None:
        """Emit one resource warning on the event bus and log it."""
        await event_bus.emit_resource_warning(
            ResourceEventData(
                resource_type=warning["type"],
                level=warning["level"],
                message=warning["message"],
                current_value=warning.get("current_value", 0.0),
                threshold=warning.get("threshold", 0.0),
                unit=warning.get("unit", "percent"),
                details=warning.get("details"),
            )
        )
        logger.warning(f"Resource warning broadcast: {warning['message']}")

    async def _maybe_broadcast_disk(self, warning: dict[str, Any], now: float) -> None:
        """Broadcast a disk warning under the persisted hourly cap.

        At most one disk broadcast per ``_disk_hourly_cap_seconds``; the
        last broadcast time and level live in the state file, so the cap
        survives backend restarts. A rise to CRITICAL breaks the cap
        once (a fuller disk is new information); the hour then restarts
        from that broadcast.
        """
        level = WarningLevel(warning["level"])
        escalated = (
            level == WarningLevel.CRITICAL and self._disk_last_level != WarningLevel.CRITICAL
        )
        if (
            not escalated
            and self._disk_last_broadcast_at > 0.0
            and now - self._disk_last_broadcast_at < self._disk_hourly_cap_seconds
        ):
            return
        await self._emit_warning(warning)
        self._disk_last_broadcast_at = now
        self._disk_last_level = level
        self._save_disk_state()

    def _disk_level(self, percent: float) -> WarningLevel | None:
        """The disk warning level for a usage percent, with hysteresis.

        Above the critical or warning line the level is direct. Inside
        the hysteresis band (warning line minus ``disk_hysteresis``) an
        active episode continues at WARNING, so a one-check dip under
        the line cannot end the episode; the band alone never starts
        one.
        """
        if percent >= self.thresholds.disk_critical:
            return WarningLevel.CRITICAL
        if percent >= self.thresholds.disk_warning:
            return WarningLevel.WARNING
        recovery = self.thresholds.disk_warning - self.thresholds.disk_hysteresis
        if self._disk_episode_active and percent >= recovery:
            return WarningLevel.WARNING
        return None

    async def check_disk(self) -> dict[str, Any] | None:
        """Check disk usage on the drive holding the project outputs."""
        try:
            from ..core.config import PROJECT_ROOT

            disk = psutil.disk_usage(str(PROJECT_ROOT))
            percent = disk.percent

            level = self._disk_level(percent)

            if level is None:
                self._disk_episode_active = False
                return None

            self._disk_episode_active = True
            critical = level == WarningLevel.CRITICAL
            word = "critical" if critical else "low"
            return {
                "type": ResourceType.DISK,
                "level": level,
                "message": f"Disk space {word}: {percent:.1f}% used",
                "current_value": percent,
                "threshold": (
                    self.thresholds.disk_critical if critical else self.thresholds.disk_warning
                ),
                "unit": "percent",
            }
        except Exception as e:
            logger.warning(f"Failed to check disk usage: {e}")

        return None

    async def check_vram(self) -> dict[str, Any] | None:
        """Check VRAM usage if GPU monitoring is available"""
        if not self._gpustat_available and not self._nvml_available:
            return None

        try:
            if self._gpustat_available:
                return await asyncio.to_thread(self._check_vram_gpustat_sync)
            elif self._nvml_available:
                return await asyncio.to_thread(self._check_vram_nvml_sync)
        except Exception as e:
            logger.warning(f"Failed to check VRAM: {e}")

        return None

    def _check_vram_gpustat_sync(self) -> dict[str, Any] | None:
        """Check VRAM using gpustat. Only raises critical when VRAM is extreme
        AND the GPU is under heavy compute load or high temperature."""
        import gpustat

        stats = gpustat.GPUStatCollection.new_query()
        if not stats.gpus:
            return None

        # Check primary GPU (index 0)
        gpu = stats.gpus[0]
        memory_used = gpu.memory_used
        memory_total = gpu.memory_total

        if memory_total == 0:
            return None

        percent = (memory_used / memory_total) * 100

        if percent < self.thresholds.vram_warning:
            return None

        # gpustat provides utilization and temperature alongside memory.
        gpu_util = getattr(gpu, "utilization", 0) or 0
        temperature = getattr(gpu, "temperature", 0) or 0

        # Only escalate to critical if VRAM is extreme AND GPU is busy or hot.
        is_critical = percent >= self.thresholds.vram_critical and (
            gpu_util >= self.thresholds.vram_critical_utilization
            or temperature >= self.thresholds.vram_critical_temperature
        )

        if is_critical:
            return {
                "type": ResourceType.VRAM,
                "level": WarningLevel.CRITICAL,
                "message": f"VRAM critical: {memory_used}MB / {memory_total}MB ({percent:.1f}%), GPU {gpu_util}%, {temperature}C",
                "current_value": percent,
                "threshold": self.thresholds.vram_critical,
                "unit": "percent",
                "details": {
                    "used_mb": memory_used,
                    "total_mb": memory_total,
                    "gpu_utilization": gpu_util,
                    "temperature_c": temperature,
                },
            }
        elif percent >= self.thresholds.vram_warning:
            return {
                "type": ResourceType.VRAM,
                "level": WarningLevel.WARNING,
                "message": f"VRAM high: {memory_used}MB / {memory_total}MB ({percent:.1f}%), GPU {gpu_util}%, {temperature}C",
                "current_value": percent,
                "threshold": self.thresholds.vram_warning,
                "unit": "percent",
                "details": {
                    "used_mb": memory_used,
                    "total_mb": memory_total,
                    "gpu_utilization": gpu_util,
                    "temperature_c": temperature,
                },
            }
        return None

    def _check_vram_nvml_sync(self) -> dict[str, Any] | None:
        """Check VRAM using pynvml. Only raises critical when VRAM is extreme
        AND the GPU is under heavy compute load or high temperature."""
        import pynvml

        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        info = pynvml.nvmlDeviceGetMemoryInfo(handle)

        memory_used = info.used // (1024 * 1024)  # Convert to MB
        memory_total = info.total // (1024 * 1024)

        if memory_total == 0:
            return None

        percent = (memory_used / memory_total) * 100

        if percent < self.thresholds.vram_warning:
            return None

        # Gather compute utilization and temperature to decide severity.
        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            gpu_util = util.gpu
        except Exception:
            gpu_util = 0

        try:
            temperature = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
        except Exception:
            temperature = 0

        # Only escalate to critical if VRAM is extreme AND GPU is busy or hot.
        is_critical = percent >= self.thresholds.vram_critical and (
            gpu_util >= self.thresholds.vram_critical_utilization
            or temperature >= self.thresholds.vram_critical_temperature
        )

        if is_critical:
            return {
                "type": ResourceType.VRAM,
                "level": WarningLevel.CRITICAL,
                "message": f"VRAM critical: {memory_used}MB / {memory_total}MB ({percent:.1f}%), GPU {gpu_util}%, {temperature}C",
                "current_value": percent,
                "threshold": self.thresholds.vram_critical,
                "unit": "percent",
                "details": {
                    "used_mb": memory_used,
                    "total_mb": memory_total,
                    "gpu_utilization": gpu_util,
                    "temperature_c": temperature,
                },
            }
        elif percent >= self.thresholds.vram_warning:
            return {
                "type": ResourceType.VRAM,
                "level": WarningLevel.WARNING,
                "message": f"VRAM high: {memory_used}MB / {memory_total}MB ({percent:.1f}%), GPU {gpu_util}%, {temperature}C",
                "current_value": percent,
                "threshold": self.thresholds.vram_warning,
                "unit": "percent",
                "details": {
                    "used_mb": memory_used,
                    "total_mb": memory_total,
                    "gpu_utilization": gpu_util,
                    "temperature_c": temperature,
                },
            }
        return None

    def _get_gpu_processes_sync(self) -> tuple[list[dict[str, Any]], bool]:
        """Get list of processes using the GPU with their memory usage.
        Uses nvidia-smi as primary source (works without admin).
        Per-process memory requires NVML accounting mode (admin needed).
        Returns (processes, memory_available)."""
        processes = []
        memory_available = False

        try:
            import subprocess

            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-compute-apps=pid,used_memory,process_name",
                    "--format=csv,noheader",
                ],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                for line in result.stdout.strip().split("\n"):
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 3:
                        try:
                            pid = int(parts[0])
                            mem_str = parts[1]
                            name = parts[2] if parts[2] != "[Insufficient Permissions]" else None
                            mem_mb = None
                            if mem_str not in ("[N/A]", ""):
                                try:
                                    mem_mb = int(mem_str.replace(" MiB", "").strip())
                                    memory_available = True
                                except ValueError:
                                    pass
                            processes.append(
                                {
                                    "pid": pid,
                                    "used_mb": mem_mb,
                                    "name": name or "unknown",
                                    "kind": "compute",
                                }
                            )
                        except ValueError:
                            pass
        except Exception:
            pass

        if not processes and self._nvml_available:
            try:
                import pynvml

                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                try:
                    procs = pynvml.nvmlDeviceGetComputeRunningProcesses_v2(handle)
                    for p in procs:
                        mem = p.usedGpuMemory
                        mem_mb = (mem // (1024 * 1024)) if mem and mem > 0 else None
                        if mem_mb and mem_mb > 0:
                            memory_available = True
                        processes.append(
                            {
                                "pid": p.pid,
                                "used_mb": mem_mb,
                                "kind": "compute",
                            }
                        )
                    gfx = pynvml.nvmlDeviceGetGraphicsRunningProcesses_v2(handle)
                    for p in gfx:
                        mem = p.usedGpuMemory
                        mem_mb = (mem // (1024 * 1024)) if mem and mem > 0 else None
                        if mem_mb and mem_mb > 0:
                            memory_available = True
                        if not any(existing["pid"] == p.pid for existing in processes):
                            processes.append(
                                {
                                    "pid": p.pid,
                                    "used_mb": mem_mb,
                                    "kind": "graphics",
                                }
                            )
                except Exception:
                    try:
                        import pynvml

                        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                        for p in pynvml.nvmlDeviceGetComputeRunningProcesses(handle):
                            processes.append({"pid": p.pid, "used_mb": None, "kind": "compute"})
                        for p in pynvml.nvmlDeviceGetGraphicsRunningProcesses(handle):
                            if not any(existing["pid"] == p.pid for existing in processes):
                                processes.append(
                                    {"pid": p.pid, "used_mb": None, "kind": "graphics"}
                                )
                    except Exception:
                        pass
            except Exception:
                pass

        if not memory_available:
            try:
                import subprocess

                result = subprocess.run(
                    ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"],
                    encoding="utf-8",
                    errors="replace",
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0 and result.stdout.strip():
                    for line in result.stdout.strip().split("\n"):
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) >= 2 and parts[1] not in ("[N/A]", ""):
                            try:
                                int(parts[1].replace(" MiB", ""))
                                memory_available = True
                                break
                            except ValueError:
                                pass
            except Exception:
                pass

        return processes, memory_available

    def _enrich_process_names_sync(self, processes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Add process names via nvidia-smi if not already populated."""
        needs_names = any(p.get("name") in (None, "unknown") for p in processes)
        if not needs_names:
            return processes
        try:
            import subprocess

            result = subprocess.run(
                ["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                name_map = {}
                for line in result.stdout.strip().split("\n"):
                    if "," in line:
                        pid_str, _, name = line.partition(",")
                        try:
                            name_map[int(pid_str.strip())] = name.strip()
                        except ValueError:
                            pass
                for proc in processes:
                    if proc.get("name") in (None, "unknown"):
                        proc["name"] = name_map.get(proc["pid"], "unknown")
        except Exception:
            pass
        return processes

    async def get_gpu_processes_human(self) -> list[dict[str, Any]]:
        """Get per-process GPU memory usage via Windows Performance Counters.

        Works on Windows 10/11 with WDDM (GeForce) without admin privileges.
        Returns list of {pid, name, mem_mb, util_pct, workload, cmdline}
        sorted by memory descending. cmdline is a trimmed display copy of
        the process command line, present only when it could be read.
        util_pct is the busiest GPU engine's load for
        the process (None when the engine counter could not be read).

        Hybrid approach:
        - Process names from CreateToolhelp32Snapshot (accurate for all processes)
        - Per-process memory from Windows Performance Counters (best-effort)
        - Ollama model size from Ollama API (accurate for llama-server.exe)
        """
        processes = []
        # Cache the win32pdh availability probe so we don't retry (and re-log)
        # every monitoring cycle on systems where pywin32 is not installed.
        if self._win32pdh_available is None:
            try:
                import win32pdh  # noqa: F401

                self._win32pdh_available = True
            except ImportError:
                self._win32pdh_available = False
                logger.debug(
                    "win32pdh not available; GPU process memory via "
                    "Windows Performance Counters will be disabled"
                )
        if self._win32pdh_available:
            processes.extend(await asyncio.to_thread(self._query_win32pdh_gpu_processes))

        # Hybrid: Query Ollama API for actual model VRAM usage
        ollama_vram = await self._get_ollama_vram_usage()
        if ollama_vram > 0:
            # Attribute Ollama model VRAM to llama-server.exe
            for proc in processes:
                if proc["name"] in ("llama-server.exe", "ollama.exe", "ollama"):
                    proc["mem_mb"] = ollama_vram
                    break
            else:
                # Ollama process not found in counter list, add it
                processes.append({"pid": 0, "name": "ollama (model)", "mem_mb": ollama_vram})

        # Workload labels for strain attribution (T-PLT-81). The command
        # line is what separates ComfyUI's python from the backend's, so
        # read it best-effort; the exe name alone mislabels both as python.
        # The live list also carries a trimmed copy for display (T-PLT-93)
        # so a plain "python" row can say which python it is; the stored
        # telemetry rows never see it (merge picks its fields explicitly).
        for proc in processes:
            cmdline = _process_cmdline(proc.get("pid"))
            proc["workload"] = classify_workload(proc.get("name"), cmdline)
            trimmed = trim_cmdline_for_display(cmdline)
            if trimmed:
                proc["cmdline"] = trimmed
        processes.sort(key=operator.itemgetter("mem_mb"), reverse=True)
        return processes

    def _query_win32pdh_gpu_processes(self) -> list[dict]:
        """Query per-process GPU memory and engine load via Performance Counters.

        Memory is the GPU Process Memory "Dedicated Usage" gauge. Load is
        the GPU Engine "Utilization Percentage" rate counter, so the query
        collects twice with a short pause and reads the second sample; per
        process the busiest engine wins, which is how Task Manager reports
        per-process GPU load. Best-effort throughout: returns whatever
        could be read if pywin32 is missing or a counter fails, with
        util_pct None on entries the engine counter never reported.
        """
        processes: list[dict] = []
        util_by_pid: dict[int, float] = {}
        try:
            import win32pdh

            hq = win32pdh.OpenQuery()
            try:
                hc_mem = win32pdh.AddCounter(hq, r"\GPU Process Memory(*)\Dedicated Usage")
                hc_eng = None
                try:
                    hc_eng = win32pdh.AddCounter(hq, r"\GPU Engine(*)\Utilization Percentage")
                except Exception:
                    hc_eng = None
                try:
                    win32pdh.CollectQueryData(hq)
                    if hc_eng is not None:
                        # A rate counter's first sample only primes it.
                        time.sleep(0.1)
                        win32pdh.CollectQueryData(hq)
                    items = win32pdh.GetFormattedCounterArray(hc_mem, win32pdh.PDH_FMT_LONG)
                    for instance, mem_bytes in items.items():
                        pid_str = instance.split("_")[1] if "_" in instance else None
                        if not pid_str:
                            continue
                        try:
                            pid = int(pid_str)
                        except ValueError:
                            continue
                        if mem_bytes <= 0 or mem_bytes >= 2**31:
                            continue
                        mem_mb = max(0, mem_bytes // (1024 * 1024))
                        name = self._get_process_name(pid)
                        processes.append({"pid": pid, "name": name, "mem_mb": mem_mb})
                    if hc_eng is not None:
                        try:
                            eng_items = win32pdh.GetFormattedCounterArray(
                                hc_eng, win32pdh.PDH_FMT_DOUBLE
                            )
                            for instance, pct in eng_items.items():
                                m = _GPU_ENGINE_PID_RE.search(instance)
                                if not m or pct is None or pct < 0:
                                    continue
                                pid = int(m.group(1))
                                if pct > util_by_pid.get(pid, -1.0):
                                    util_by_pid[pid] = float(pct)
                        except Exception as e:
                            logger.debug(f"GPU engine counter read failed: {e}")
                finally:
                    win32pdh.RemoveCounter(hc_mem)
                    if hc_eng is not None:
                        win32pdh.RemoveCounter(hc_eng)
            finally:
                win32pdh.CloseQuery(hq)
        except Exception as e:
            logger.debug(f"GPU process counter query failed: {e}")

        by_pid = {p["pid"]: p for p in processes}
        for pid, pct in util_by_pid.items():
            entry = by_pid.get(pid)
            if entry is not None:
                entry["util_pct"] = round(pct, 1)
            elif pct >= 1.0:
                # Compute with no dedicated memory still heats the card;
                # keep the process visible to attribution.
                processes.append(
                    {
                        "pid": pid,
                        "name": self._get_process_name(pid),
                        "mem_mb": 0,
                        "util_pct": round(pct, 1),
                    }
                )
        for p in processes:
            p.setdefault("util_pct", None)
        return processes

    async def _get_ollama_resident_models(self) -> list[dict[str, Any]] | None:
        """Ollama models currently resident, from /api/ps (T-PLT-96).

        Returns [{name, vram_mb}] for every loaded model. An empty
        list means the API answered and nothing is loaded; None
        means the API could not be reached, which callers store as
        unknown rather than as an empty card.

        Cached for _ollama_resident_ttl_seconds (60s) so the resource
        monitoring loop doesn't hit Ollama every 30s. Ollama residency
        only changes when models are loaded/unloaded.
        """
        now = time.monotonic()
        if self._ollama_resident_cache is not None:
            ts, cached = self._ollama_resident_cache
            if now - ts < self._ollama_resident_ttl_seconds:
                return cached

        def _sync_fetch() -> list[dict[str, Any]] | None:
            try:
                import json
                import urllib.request

                from ..core.urls import ollama_url

                req = urllib.request.Request(ollama_url("/api/ps"))
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read())
                out: list[dict[str, Any]] = []
                for m in data.get("models", []):
                    name = m.get("name")
                    if not name:
                        continue
                    out.append(
                        {
                            "name": name,
                            "vram_mb": int((m.get("size_vram") or 0) // (1024 * 1024)),
                        }
                    )
                return out
            except Exception:
                return None

        result = await asyncio.to_thread(_sync_fetch)
        self._ollama_resident_cache = (now, result)
        return result

    async def _get_ollama_vram_usage(self) -> int:
        """Query Ollama API for loaded model size in MB. Returns 0 if unavailable."""

        def _sync_fetch() -> int:
            try:
                import json
                import urllib.request

                from ..core.urls import ollama_url

                req = urllib.request.Request(ollama_url("/api/ps"))
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read())
                    models = data.get("models", [])
                    if models:
                        size_vram = models[0].get("size_vram", 0)
                        if size_vram:
                            return max(0, int(size_vram // (1024 * 1024)))
            except Exception:
                pass
            return 0

        return await asyncio.to_thread(_sync_fetch)

    @staticmethod
    def _get_process_name(pid: int) -> str:
        """Get process name from PID. Uses CreateToolhelp32Snapshot (works for protected processes)."""
        try:
            import ctypes

            class PROCESSENTRY32(ctypes.Structure):
                # ClassVar: ctypes reads _fields_ off the class itself; the
                # annotation keeps RUF012 (mutable class default) quiet
                # without weakening the rule for the rest of the file.
                _fields_: ClassVar = [
                    ("dwSize", ctypes.c_ulong),
                    ("cntUsage", ctypes.c_ulong),
                    ("th32ProcessID", ctypes.c_ulong),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", ctypes.c_ulong),
                    ("cntThreads", ctypes.c_ulong),
                    ("th32ParentProcessID", ctypes.c_ulong),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_ulong),
                    ("szExeFile", ctypes.c_char * 260),
                ]

            TH32CS_SNAPPROCESS = 0x00000002
            hSnapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
            if hSnapshot == -1:
                return f"PID {pid}"
            try:
                pe32 = PROCESSENTRY32()
                pe32.dwSize = ctypes.sizeof(PROCESSENTRY32)
                if ctypes.windll.kernel32.Process32First(hSnapshot, ctypes.byref(pe32)):
                    while True:
                        if pe32.th32ProcessID == pid:
                            name = pe32.szExeFile.decode("utf-8", errors="ignore")
                            return name
                        if not ctypes.windll.kernel32.Process32Next(hSnapshot, ctypes.byref(pe32)):
                            break
            finally:
                ctypes.windll.kernel32.CloseHandle(hSnapshot)
        except Exception:
            pass
        return f"PID {pid}"

    async def _get_gpu_processes(self) -> tuple[list[dict[str, Any]], bool]:
        """Async wrapper around _get_gpu_processes_sync."""
        return await asyncio.to_thread(self._get_gpu_processes_sync)

    async def _enrich_process_names(self, processes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Async wrapper around _enrich_process_names_sync."""
        return await asyncio.to_thread(self._enrich_process_names_sync, processes)

    async def get_gpu_snapshot(self) -> dict[str, Any]:
        """Get a full GPU snapshot for visibility: memory, utilization,
        temperature, and per-process breakdown.

        Cached for _gpu_snapshot_ttl_seconds (60s) so the Health page and
        resource monitoring loop don't reprobe NVML/nvidia-smi/Ollama on
        every poll. GPU state only changes when the user installs/uninstalls
        a model or driver.
        """
        now = time.monotonic()
        if self._gpu_snapshot_cache is not None:
            ts, cached = self._gpu_snapshot_cache
            if now - ts < self._gpu_snapshot_ttl_seconds:
                return cached

        snapshot: dict[str, Any] = {"available": False}

        # Primary: NVML (pynvml/gpustat)  # noqa: ERA001 - section label, not disabled code
        if self._nvml_available:
            try:

                def _nvml_snapshot():
                    import pynvml

                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)

                    mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                    temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)

                    processes, memory_available = self._get_gpu_processes_sync()
                    processes = self._enrich_process_names_sync(processes)
                    power_w, power_limit_w = _nvml_power_watts(handle)
                    return {
                        "available": True,
                        "name": pynvml.nvmlDeviceGetName(handle),
                        "memory_used_mb": mem.used // (1024 * 1024),
                        "memory_free_mb": mem.free // (1024 * 1024),
                        "memory_total_mb": mem.total // (1024 * 1024),
                        "memory_percent": round((mem.used / mem.total) * 100, 1)
                        if mem.total
                        else 0,
                        "gpu_utilization": util.gpu,
                        "memory_controller_utilization": util.memory,
                        "temperature_c": temp,
                        "power_draw_w": power_w,
                        "power_limit_w": power_limit_w,
                        "processes": processes,
                        "memory_available": memory_available,
                    }

                snap = await asyncio.to_thread(_nvml_snapshot)
                # Hybrid enrichment: if NVML couldn't attribute per-process VRAM
                # on WDDM, use the Ollama API for llama-server / Ollama processes.
                # This runs AFTER the snapshot thread so it never perturbs NVML reads.
                if not snap.get("memory_available"):
                    await self._enrich_snapshot_ollama(snap)
                self._gpu_snapshot_cache = (now, snap)
                return snap
            except Exception as e:
                logger.warning(f"Failed to get GPU snapshot via NVML: {e}")

        # Fallback: torch.cuda (works even when pynvml fails on WDDM/system python)
        torch_snap = await self._torch_gpu_snapshot()
        if torch_snap is not None:
            self._gpu_snapshot_cache = (now, torch_snap)
            return torch_snap

        self._gpu_snapshot_cache = (now, snapshot)
        return snapshot

    async def _enrich_snapshot_ollama(self, snap: dict[str, Any]) -> None:
        """Attribute Ollama model VRAM to a process entry via the Ollama API."""
        try:
            ollama_vram = await self._get_ollama_vram_usage()
            if ollama_vram <= 0:
                return
            for proc in snap.get("processes", []):
                name = (proc.get("name") or "").lower()
                if "llama" in name or "ollama" in name:
                    proc["used_mb"] = ollama_vram
                    proc["enriched"] = "ollama-api"
                    break
            else:
                snap.setdefault("processes", []).append(
                    {
                        "pid": 0,
                        "used_mb": ollama_vram,
                        "name": "ollama (model)",
                        "kind": "compute",
                        "enriched": "ollama-api",
                    }
                )
            snap["memory_available"] = True
            # Debug-level: this fires every monitor cycle
            # while a model is resident - INFO spammed the log.
            logger.debug("Ollama VRAM enrichment applied: %s MB", ollama_vram)
        except Exception as _e:
            logger.debug("Ollama enrichment skipped: %s", _e)

    @staticmethod
    async def _torch_gpu_snapshot() -> dict[str, Any] | None:
        """GPU snapshot via torch.cuda when NVML is unavailable."""
        try:
            import torch

            if not torch.cuda.is_available():
                return None
            props = torch.cuda.get_device_properties(0)
            free, total = torch.cuda.mem_get_info(0)
            used = total - free
            smi_draw, smi_limit = _power_from_nvidia_smi()
            return {
                "available": True,
                "name": props.name,
                "memory_used_mb": used // (1024 * 1024),
                "memory_free_mb": free // (1024 * 1024),
                "memory_total_mb": total // (1024 * 1024),
                "memory_percent": round((used / total) * 100, 1) if total else 0,
                # NVML is unavailable on this path, so utilization, memory-controller
                # utilization, and temperature are unknown — report null, not a
                # fabricated 0 that renders as a real idle-GPU measurement.
                "gpu_utilization": None,
                "memory_controller_utilization": None,
                "temperature_c": None,
                "power_draw_w": smi_draw,
                "power_limit_w": smi_limit,
                "processes": [],
                "memory_available": True,
                "fallback": "torch.cuda",
            }
        except Exception as e:
            logger.debug(f"torch.cuda fallback failed: {e}")
            return None

    async def cleanup_system_memory(self, *, force_ollama_offload: bool = False) -> dict[str, Any]:
        """Attempt to free system RAM when critical. Returns actions taken.

        ``force_ollama_offload`` skips the RAM>=85% gate on the Ollama
        offload step; used when the trigger is VRAM-critical rather than
        RAM-critical, where resident GPU models are the actual problem.
        """
        actions = []
        try:
            import gc

            collected = gc.collect()
            actions.append(f"gc.collect: {collected} objects")
        except Exception as e:
            actions.append(f"gc failed: {e}")

        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
                actions.append("torch.cuda.empty_cache")
        except Exception:
            pass

        # Clear old temp files and job sidecars older than 7 days
        self._cleanup_old_temp_files(actions)

        # Try to offload Ollama via the VRAM manager if still high
        await self._maybe_offload_ollama(actions, force=force_ollama_offload)

        return {"actions": actions}

    @staticmethod
    def _cleanup_old_temp_files(actions: list[str]) -> None:
        """Delete files older than 7 days in known output dirs (keep 5 newest)."""
        try:
            import time
            from pathlib import Path

            from ..core.config import PROJECT_ROOT

            for sub in [
                "output/video",
                "output/previews",
                "output/generated_3d",
                "output/audio_analysis",
            ]:
                p = Path(PROJECT_ROOT) / sub
                if not p.exists():
                    continue
                files = sorted(p.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
                for f in files[5:]:
                    try:
                        if f.is_file() and time.time() - f.stat().st_mtime > 7 * 86400:
                            f.unlink()
                            actions.append(f"removed old {f.name}")
                    except Exception:
                        pass
        except Exception:
            pass

    @staticmethod
    async def _maybe_offload_ollama(actions: list[str], *, force: bool = False) -> None:
        """Offload Ollama models when system RAM is still >= 85%.

        ``force`` (VRAM-critical trigger) offloads regardless of RAM --
        the resident GPU model is what must leave the card.
        """
        try:
            import psutil

            if force or psutil.virtual_memory().percent >= 85:
                from ..services.vram_adapters import _unload_ollama_models

                unloaded = await _unload_ollama_models()
                if unloaded:
                    actions.append(f"offloaded ollama: {', '.join(unloaded)}")
        except Exception:
            pass

    async def _maybe_auto_cleanup(self, *, for_vram: bool = False) -> Any:
        """Run destructive cleanup at most once per cooldown window.

        ``for_vram`` marks a VRAM-critical trigger: it uses a separate
        cooldown clock and forces the Ollama offload step regardless of
        system RAM. Returns the cleanup actions taken, or a skip marker.
        Warnings keep broadcasting every cycle regardless - only the
        cleanup is throttled.
        """
        now = time.monotonic()
        last = self._last_vram_cleanup_at if for_vram else self._last_auto_cleanup_at
        if now - last < self._cleanup_cooldown_seconds:
            return "skipped (cooldown)"
        if for_vram:
            self._last_vram_cleanup_at = now
            cleanup = await self.cleanup_system_memory(force_ollama_offload=True)
        else:
            self._last_auto_cleanup_at = now
            cleanup = await self.cleanup_system_memory()
        trigger = "VRAM" if for_vram else "RAM"
        logger.warning(f"{trigger} critical, cleanup: {cleanup['actions']}")
        return cleanup["actions"]

    async def check_all(self) -> list[dict[str, Any]]:
        """Check all resources and return list of warnings"""
        warnings = []

        # Check memory -- auto-cleanup on critical
        mem_warning = await self.check_memory()
        if mem_warning:
            if mem_warning["level"] == WarningLevel.CRITICAL:
                mem_warning["cleanup"] = await self._maybe_auto_cleanup()
            warnings.append(mem_warning)

        # Check disk
        disk_warning = await self.check_disk()
        if disk_warning:
            warnings.append(disk_warning)

        # Check VRAM
        vram_warning = await self.check_vram()
        if vram_warning:
            # Include process breakdown (with names) in warning details for visibility
            processes, _ = await self._get_gpu_processes()
            vram_warning["details"]["processes"] = await self._enrich_process_names(processes)
            if vram_warning["level"] == WarningLevel.CRITICAL:
                # VRAM-critical gets the same throttled cleanup RAM-critical
                # gets, with the Ollama offload forced on regardless of RAM.
                vram_warning["cleanup"] = await self._maybe_auto_cleanup(for_vram=True)
            warnings.append(vram_warning)

        # VRAM Manager: Check and prevent OOM
        from ..services.vram_manager import vram_manager

        oom_prevention = await vram_manager.check_and_prevent_oom()
        if oom_prevention:
            vram_percent = oom_prevention.get("vram_percent", 0)
            warnings.append(
                {
                    "type": ResourceType.VRAM,
                    "level": WarningLevel.CRITICAL,
                    "message": f"VRAM OOM prevention triggered: {oom_prevention['action']}",
                    "current_value": vram_percent,
                    "threshold": self.thresholds.vram_critical,
                    "unit": "percent",
                    "action": oom_prevention,
                }
            )

        return warnings

    async def broadcast_warnings(self, warnings: list[dict[str, Any]]):
        """Broadcast resource warnings via event bus (reaches SSE + WS).

        Throttled to at most one notification per resource type per
        ``_broadcast_interval_seconds`` (5 minutes, owner rule 2026-12-08):
        while a resource stays above its threshold, repeats inside the
        window are suppressed, level changes included - a percentage
        wiggling across the warning/critical line is one alert, not a
        stream of them. Non-critical levels are additionally capped at
        ``_max_broadcasts_per_episode`` notifications per warning episode.
        Episode state resets when the resource stops warning, so a fresh
        episode notifies again. Disk warnings are the exception: they
        follow the persisted hourly cap in ``_maybe_broadcast_disk``.
        """
        import time as _time

        now = _time.time()
        warned_types = {w["type"] for w in warnings}
        for warning in warnings:
            resource_type = warning["type"]
            level = warning["level"]
            if resource_type == ResourceType.DISK:
                # Disk runs its own hourly-cap policy; the generic
                # episode cap and 5-minute throttle do not apply.
                await self._maybe_broadcast_disk(warning, now)
                continue
            last_level = self._last_warnings.get(resource_type)
            last_broadcast = self._last_broadcast_time.get(resource_type, 0.0)
            broadcast_count = self._broadcast_counts.get(resource_type, 0)

            capped = (
                level != WarningLevel.CRITICAL
                and broadcast_count >= self._max_broadcasts_per_episode
            )

            # Broadcast only once the per-resource interval has elapsed.
            # A level change inside the window does not re-alert: the owner
            # was already told this resource is over threshold within the
            # last 5 minutes.
            should_broadcast = not capped and (
                (now - last_broadcast) >= self._broadcast_interval_seconds
            )

            if should_broadcast:
                await self._emit_warning(warning)
                self._last_broadcast_time[resource_type] = now
                self._broadcast_counts[resource_type] = broadcast_count + 1

            # Track last seen level
            if last_level != level:
                self._last_warnings[resource_type] = level

        # Cleanup stale entries (resource types no longer being warned about)
        stale_keys = [k for k in self._last_warnings if k not in warned_types]
        for key in stale_keys:
            del self._last_warnings[key]
        stale_counts = [k for k in self._broadcast_counts if k not in warned_types]
        for key in stale_counts:
            del self._broadcast_counts[key]

    def shutdown(self) -> None:
        """Shut down NVML and release GPU handles.

        Called on app shutdown to avoid leaking the NVML handle across
        process restarts.
        """
        if self._nvml_available:
            try:
                import pynvml

                pynvml.nvmlShutdown()
                self._nvml_available = False
                logger.debug("ResourceMonitor: NVML shutdown complete")
            except Exception as exc:
                logger.debug("ResourceMonitor: NVML shutdown failed: %s", exc)


def _default_disk_state_path() -> Path:
    from ..core.config import PROJECT_ROOT

    return PROJECT_ROOT / "storage" / "resource-monitor-state.json"


# Global resource monitor instance
resource_monitor = ResourceMonitor(state_path=_default_disk_state_path())

# GPU telemetry retention policy.
#
# gpu_telemetry stores a full JSON process list per snapshot (~3.5 KB), sampled
# every 30 s. Unbounded, that table reached 125,856 rows / ~417 MB of a 549 MB
# database within a month, while the studio's actual content is ~50 audio files.
# Retention therefore has to be driven by elapsed wall-clock time.
#
# It previously was not: the guard was `int(event_loop.time()) % 1000 < 10`,
# a test unrelated to age that fired only when the monotonic clock landed in a
# narrow band - measured at ~1.7% of cycles. These two helpers make the policy
# explicit and directly testable, so the loop-counter bug cannot return.
GPU_TELEMETRY_KEEP_DAYS = 7
GPU_PRUNE_INTERVAL_SECONDS = 15 * 60


def next_prune_time() -> float:
    """The monotonic time at which the next telemetry prune is due."""
    return time.monotonic() + GPU_PRUNE_INTERVAL_SECONDS


def prunes_due(due_at: float, now: float | None = None) -> bool:
    """True once `due_at` has passed on the monotonic clock."""
    return (time.monotonic() if now is None else now) >= due_at


# Resource monitoring intervals: sparse when idle, frequent during workloads.
_RESOURCE_MONITOR_IDLE_INTERVAL: float = 60.0  # 60s when no heavy job running
_RESOURCE_MONITOR_HEAVY_INTERVAL: float = 5.0  # 5s during heavy GPU workloads


async def resource_monitoring_loop(interval_seconds: float = 30.0):
    """
    Background loop that monitors resources and broadcasts warnings.
    Args:
        interval_seconds: How often to check resources (default: 30 seconds)
    """
    logger.info(f"Resource monitoring started (interval: {interval_seconds}s)")

    # Telemetry retention. Pruning is driven by elapsed wall-clock time rather
    # than a loop counter: the previous guard was
    # `int(event_loop.time()) % 1000 < 10`, which relates to nothing and so fired
    # only when the monotonic clock happened to be in a narrow band. gpu_telemetry
    # grew to 125k rows / ~417 MB because of it. Elapsed time is what the
    # retention window actually means, so measure that.
    next_gpu_prune = next_prune_time()
    cycle = 0
    proc = psutil.Process()

    while True:
        cycle += 1
        try:
            warnings = await resource_monitor.check_all()
            # Called unconditionally: an empty list is what resets per-episode
            # broadcast caps for resources that just recovered.
            await resource_monitor.broadcast_warnings(warnings)
            # Persistent GPU trending -- log snapshot to DB every cycle for pattern mapping
            try:
                snap = await resource_monitor.get_gpu_snapshot()
                if snap.get("available"):
                    from ..core.database import cleanup_old_gpu_telemetry, log_gpu_telemetry

                    # Attribution (T-PLT-81): store the WDDM process list
                    # (real per-process memory, engine load, workload label)
                    # merged over the snapshot's NVML list, so a hot stretch
                    # in the history names what caused it. Best-effort: on
                    # any failure the snapshot's own list is stored as before.
                    telemetry_processes = snap.get("processes")
                    try:
                        human = await resource_monitor.get_gpu_processes_human()
                        if human:
                            telemetry_processes = merge_telemetry_processes(
                                snap.get("processes"), human
                            )
                    except Exception as _e:
                        logger.debug(f"GPU process attribution skipped: {_e}")
                    # Residency (T-PLT-96): which Ollama models were
                    # resident at sample time, so the history can name
                    # the model behind a hot or busy stretch, not just
                    # the process. Best-effort like attribution above.
                    telemetry_models = None
                    try:
                        telemetry_models = await resource_monitor._get_ollama_resident_models()
                    except Exception as _e:
                        logger.debug(f"GPU model residency skipped: {_e}")
                    await asyncio.to_thread(
                        log_gpu_telemetry, snap, telemetry_processes, telemetry_models
                    )
            except Exception as _e:
                logger.debug(f"GPU telemetry log skipped: {_e}")
            # Retention prune runs on wall-clock cadence regardless of GPU
            # availability: gpu_telemetry, log_events, system_resources, and
            # test_results all grow unbounded without it.
            if prunes_due(next_gpu_prune):
                try:
                    from ..core.database import (
                        cleanup_old_gpu_telemetry,
                        cleanup_old_log_events,
                        cleanup_old_system_resources,
                        cleanup_old_test_results,
                    )

                    await asyncio.to_thread(cleanup_old_gpu_telemetry, GPU_TELEMETRY_KEEP_DAYS)
                    await asyncio.to_thread(cleanup_old_log_events, 30)
                    await asyncio.to_thread(cleanup_old_system_resources, 7)
                    await asyncio.to_thread(cleanup_old_test_results, 30)
                except Exception as _e:
                    logger.debug(f"Telemetry prune skipped: {_e}")
                next_gpu_prune = next_prune_time()
            # Backend footprint, every ~5 min: a slow climb in tasks,
            # threads, handles, or RSS is the earliest leak signal.
            if cycle % 10 == 0:
                try:
                    logger.info(
                        "Backend footprint: tasks=%d threads=%d handles=%d "
                        "rss_mb=%d sse_clients=%d",
                        len(asyncio.all_tasks()),
                        proc.num_threads(),
                        proc.num_handles(),
                        proc.memory_info().rss // (1024 * 1024),
                        await sse_manager.connection_count(),
                    )
                except Exception as _e:
                    logger.debug(f"Footprint log skipped: {_e}")
        except Exception as e:
            logger.error(f"Error in resource monitoring loop: {e}")

        # Dynamic interval: frequent during GPU workloads, sparse when idle.
        running_job = queue_manager._running_job
        heavy = False
        if running_job is not None:
            job_type = running_job.job_type
            job_type_value = job_type.value if hasattr(job_type, "value") else str(job_type)
            heavy = job_type_value in {
                "music_video",
                "music_video_preview",
                "narrative_video",
                "scene_render",
                "comfyui_workflow",
                "remotion_render",
                "visualizer",
                "storyboard_generation",
            }
        current_interval = (
            _RESOURCE_MONITOR_HEAVY_INTERVAL if heavy else _RESOURCE_MONITOR_IDLE_INTERVAL
        )
        await asyncio.sleep(current_interval)
