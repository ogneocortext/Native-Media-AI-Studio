"""Core adapters must appear in aggregate health even when lazy (T-PLT-206).

The registry creates the Ollama adapter lazily, on first use. The health
monitor enumerated only already-created adapters, so after a backend
restart — until some feature happened to touch Ollama — the aggregate
health (and the sidebar SYSTEM panel fed by it) had no Ollama row at all.
These tests pin the fix: enumerating adapters instantiates the core pair
(comfyui, ollama) first, so they always report their real status.
"""

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import app.adapters.registry as registry_module
from app.diagnostics.health import HealthMonitor


class FakeAdapter:
    def __init__(self, name: str):
        self.name = name
        self.base_url = "http://127.0.0.1:9"

    async def health_check(self) -> bool:
        return False


class FakeRegistry:
    """Emulates the real registry's lazy creation semantics."""

    def __init__(self):
        self._adapters: dict[str, FakeAdapter] = {}
        self.created: list[str] = []

    def get(self, name: str):
        if name not in self._adapters:
            self._adapters[name] = FakeAdapter(name)
            self.created.append(name)
        return self._adapters[name]

    def get_all_adapters(self):
        return dict(self._adapters)


@pytest.mark.asyncio
async def test_check_all_adapters_includes_lazy_core_adapters(monkeypatch):
    fake = FakeRegistry()
    monkeypatch.setattr(registry_module, "adapter_registry", fake)

    results = await HealthMonitor().check_all_adapters()

    assert "comfyui" in results
    assert "ollama" in results
    assert set(fake.created) == {"comfyui", "ollama"}
    # The fake adapters are down; the rows must say so, not vanish.
    assert results["ollama"]["status"] == "offline"
