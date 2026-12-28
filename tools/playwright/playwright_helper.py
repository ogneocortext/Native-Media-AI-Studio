"""
Reliable Playwright helper for MCP servers and regular scripting.

Fixes the recurring "spawn EFTYPE / WinError 193" failure on this machine:
Python Playwright tries to launch chrome-headless-shell.exe by default, but
that binary is corrupted on this workstation (WinError 193: not a valid
Win32 application). The regular chrome.exe from any installed Chromium
revision works fine.

Usage:
    from tools.playwright.playwright_helper import launch_browser, screenshot

    async def main():
        async with launch_browser() as browser:
            page = await browser.new_page()
            await page.goto("http://127.0.0.1:5173/render/visualizer")
            await screenshot(page, "docs/scratch/out.png")

Key design decisions:
- executable_path points to the working chrome.exe, bypassing the corrupted
  chrome-headless-shell.exe entirely.
- --no-sandbox is required because Playwright runs as root/admin in CI and
  agent contexts on this machine.
- --disable-gpu and --use-gl=swiftshader avoid GPU driver issues on the
  GTX 1070 Ti / Pascal card.
- All browser processes are cleaned up on context exit, so orphaned
  chrome-headless-shell.exe processes don't accumulate and lock DLLs.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

# Locate the proven-working Chromium build.
#
# Only chromium-1259 is kept load-bearing (the 2026-12-19 realignment:
# Playwright 1.66.0 exact-pinned, @playwright/mcp 0.0.88, this helper,
# and the global Kilo pin all on the one build). The older 1255 build
# comes out once 1259 is verified on the rig; Playwright cache builds
# need no impact report before deletion (owner's ruling, 2026-12-19).
_MS_PLAYWRIGHT = Path(
    os.environ.get(
        "PLAYWRIGHT_BROWSERS_PATH",
        r"C:\Users\Aomega Imaging\AppData\Local\ms-playwright",
    )
)

_CHROME_EXE = _MS_PLAYWRIGHT / "chromium-1259" / "chrome-win64" / "chrome.exe"


def find_chrome_exe() -> str:
    """Return the path to the proven-working chrome.exe (Chromium 1259)."""
    if not _CHROME_EXE.exists():
        raise FileNotFoundError(
            f"Chromium 1259 chrome.exe not found at {_CHROME_EXE}. "
            "ms-playwright cache may be missing the pinned build."
        )
    if _CHROME_EXE.stat().st_size < 1_000_000:
        raise FileNotFoundError(f"{_CHROME_EXE} is not a valid PE binary (too small).")
    return str(_CHROME_EXE)


@asynccontextmanager
async def launch_browser(
    *,
    headless: bool = True,
    executable_path: str | None = None,
    extra_args: list[str] | None = None,
) -> Browser:
    """
    Launch a Chromium browser reliably.

    Uses executable_path to point at the working chrome.exe, bypassing the
    corrupted chrome-headless-shell.exe that causes "spawn EFTYPE" /
    "WinError 193: not a valid Win32 application" on this workstation.

    Parameters
    ----------
    headless : bool
        Run headless (no visible window). Default True.
    executable_path : str | None
        Override the auto-detected chrome.exe path.
    extra_args : list[str] | None
        Additional Chrome command-line flags.

    Yields
    ------
    Browser
        A launched Playwright Browser instance.
    """
    exe = executable_path or find_chrome_exe()
    args = [
        "--no-sandbox",
        "--disable-gpu",
        "--use-gl=swiftshader",
        "--enable-unsafe-swiftshader",
        "--enable-features=UnsafeSwiftshader",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-features=site-per-process",
    ]
    if extra_args:
        args.extend(extra_args)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            executable_path=exe,
            args=args,
        )
        try:
            yield browser
        finally:
            await browser.close()


@asynccontextmanager
async def launch_context(
    *,
    headless: bool = True,
    viewport: dict | None = None,
    **kwargs,
) -> BrowserContext:
    """
    Launch a browser and return a context (with automatic page cleanup).

    Yields a BrowserContext. Any pages created from it are not auto-closed;
    callers should close pages they create, or use `open_page()` below.
    """
    async with launch_browser(headless=headless, **kwargs) as browser:
        context = await browser.new_context(
            viewport=viewport or {"width": 1280, "height": 800},
        )
        try:
            yield context
        finally:
            await context.close()


async def open_page(context: BrowserContext, url: str, wait_until: str = "load") -> Page:
    """Open a page in the given context, navigate to url, and return it."""
    page = await context.new_page()
    await page.goto(url, wait_until=wait_until)
    return page


async def screenshot(
    page: Page,
    path: str | Path,
    *,
    full_page: bool = True,
    timeout_ms: int = 30_000,
) -> None:
    """Take a screenshot and save it to path."""
    await page.wait_for_timeout(timeout_ms // 10)  # let the page settle
    await page.screenshot(path=str(path), full_page=full_page)


__all__ = [
    "find_chrome_exe",
    "launch_browser",
    "launch_context",
    "open_page",
    "screenshot",
]
