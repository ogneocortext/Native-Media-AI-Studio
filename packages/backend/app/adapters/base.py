"""
Base adapter interface for external AI services.

Extends :class:`app.services.adapters.adapter_base.AdapterBase` with
HTTP-specific functionality: base URL, generate/repair methods, and the
``generate_with_fallback`` convenience method.

Dependency direction: api -> services -> adapters. This module imports
only from sibling adapter modules and app.core.http.
"""

from __future__ import annotations

import logging
from abc import abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

from .adapter_base import (  # noqa: F401  # type: ignore[reportUnusedImport]
    AdapterBase,
    AdapterStatus,
    _handle_adapter_error,
)

logger = logging.getLogger(__name__)


class BaseAdapter(AdapterBase):
    """
    Base class for service adapters.

    Extends :class:`~app.services.adapters.adapter_base.AdapterBase`
    with HTTP-specific concerns: base URL, generate/repair methods, and
    the ``generate_with_fallback`` convenience method.

    Subclasses implement ``get_vram_status`` (or equivalent health check)
    and ``generate`` (the actual generation logic).
    """

    def __init__(self, base_url: str, name: str, *, mock_mode: bool = False):
        """
        Initialize the adapter.

        Args:
            base_url: Base URL for the external service
            name: Human-readable name for this adapter
            mock_mode: If True, skip service checks and use mock directly
        """
        self.base_url = base_url.rstrip("/") if not mock_mode else "mock://internal"
        super().__init__(name=name, mock_mode=mock_mode)

    @staticmethod
    def _thinking_budget(requested: int) -> int:
        """Effective output budget when thinking is on: ``max(requested*4, 1024)``.

        Reasoning tokens spend from the same budget as the answer, so a
        caller-sized budget mostly evaporates into the trace and returns
        empty content with ``done_reason="length"`` — the well-documented
        local reasoning-model failure (Herd's measured defaults, fleet
        data 2026: 1000-token budgets return empty on reasoning-heavy
        models, 4000 works). Generation stops at the answer token, so a
        larger ceiling costs nothing when thinking is short. Replaces
        the previous flat +200 headroom, far too small against measured
        reasoning traces of 400–800+ tokens (T-PLT-142).
        """
        return max(int(requested) * 4, 1024)

    @staticmethod
    def _retry_budget(current: int) -> int:
        """Budget for the single empty-content retry: ``max(current*2, 2048)``.

        Shared by every adapter retry site (T-PLT-143; the computation
        was copy-pasted at three sites in T-PLT-142). When the caller
        set no budget (``current == 0``), the 2048 floor deliberately
        caps the retry: the first attempt already hit the server's own
        default cap and came back empty, so the second chance stays
        bounded instead of running unbounded.
        """
        return max(int(current) * 2, 2048)

    @staticmethod
    def _attempt_total(
        first: dict[str, Any] | None, second: dict[str, Any], key: str
    ) -> Any:
        """Counter value across a retried call: first + second attempt.

        A retried call really spent both attempts; reporting only the
        retry's counters under-reports the cost hardware_benchmark
        reads (T-PLT-143). Returns the second attempt's value when no
        retry happened or only it carries one, the first's when only it
        does, and None when neither does — matching the single-attempt
        return shape.
        """
        if not first or first is second:
            return second.get(key)
        a, b = first.get(key), second.get(key)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a + b
        return b if b is not None else a

    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the service is available.

        Returns:
            True if the service is reachable and healthy
        """

    @abstractmethod
    async def generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Generate content with given parameters.

        Args:
            params: Dictionary of generation parameters

        Returns:
            Dictionary containing at minimum:
            - image: base64 encoded image (for image adapters)
            - seed: generation seed used
            - info: additional info about the generation
        """

    @abstractmethod
    async def _mock_generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Mock generation for testing without external service.

        This method should return realistic mock data that matches
        the format of the real generate() method output.

        Args:
            params: Dictionary of generation parameters

        Returns:
            Mock response matching the real generate() method output format
        """

    async def generate_with_fallback(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Generate content -- fails fast when service unavailable unless mock_mode=True.

        Previous behavior silently returned a 1x1 mock PNG when ComfyUI was down,
        masking failures. Per user request to replace mocks with functioning features,
        we now surface the real error so the UI can show it.
        """
        if self._mock_mode:
            logger.info(f"{self.name}: Running in mock mode (explicit)")
            return await self._mock_generate(params)

        # Require real service to be healthy
        healthy = await self.health_check()
        if not healthy:
            self.set_status(AdapterStatus.OFFLINE)
            raise RuntimeError(
                f"{self.name} unavailable at {self.base_url}. "
                f"Start the service or set MOCK_GENERATION=true for placeholder output."
            )

        try:
            result = await self.generate(params)
            self.record_activity()
            self.set_status(AdapterStatus.AVAILABLE)
            return result
        except Exception as e:
            self.set_status(AdapterStatus.ERROR)
            logger.error("%s: Real service failed: %s", self.name, e)
            raise

    async def repair(self, data: dict[str, Any]) -> dict[str, Any]:
        """
        Repair model output against available sources.

        Subclasses override this to validate and repair model-generated
        recipes against available sources. Returns a tuple of
        ``(recipe, warnings)`` where ``warnings`` lists every repair made
        so nothing is silent.
        """
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Activity tracking (stubs -- subclasses like OllamaAdapter/AtomicChatAdapter
    # override with real implementations)
    # ------------------------------------------------------------------

    def set_activity(
        self,
        model: str,
        task: str = "generate",
        description: str = "",
        timeout: float = 180,
    ) -> None:
        """Register that a model is actively processing a task."""
        return None

    def clear_activity(self, model: str) -> None:
        """Mark a model's current task as complete."""
        return None

    def get_activity(self) -> dict[str, dict[str, Any]]:
        """Get all currently active tasks."""
        return {}

    # ------------------------------------------------------------------
    # Tool definitions (stub -- OllamaAdapter overrides)
    # ------------------------------------------------------------------

    def get_tool_definitions(self) -> list[dict[str, Any]]:
        """Return the built-in tool definitions for this adapter."""
        return []

    # ------------------------------------------------------------------
    # Chat (stub -- OllamaAdapter/AtomicChatAdapter override)
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        *,
        stream: bool = False,
        think: bool | str | None = None,
        format: Any | None = None,
        keep_alive: str | int | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | AsyncIterator[dict[str, Any]]:
        """Chat completion with tool calling support."""
        raise NotImplementedError(f"{self.name} does not support chat")

    # ------------------------------------------------------------------
    # Tool execution (stub -- OllamaAdapter overrides)
    # ------------------------------------------------------------------

    async def execute_tool_call(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        tools_config: dict[str, Any],
    ) -> str:
        """Execute a tool call and return the result."""
        raise NotImplementedError(f"{self.name} does not support tool execution")

    # ------------------------------------------------------------------
    # Submit-only (stub -- ComfyUIAdapter overrides)
    # ------------------------------------------------------------------

    async def submit_only(self, params: dict[str, Any]) -> str:
        """Submit a generation job and return the prompt id immediately."""
        raise NotImplementedError(f"{self.name} does not support submit_only")
