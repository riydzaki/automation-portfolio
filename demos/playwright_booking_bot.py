"""Resilient multi-account Playwright booking worker with proxy and retry support."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AccountSession:
    """Isolated browser profile configuration for a single client account."""

    account_id: str
    storage_state_path: Path
    proxy_url: str | None = None
    max_retries: int = 3


@dataclass
class SlotCheckResult:
    """Outcome of a single slot-monitoring and booking pass."""

    account_id: str
    slot_found: str | None
    booked: bool
    attempts: int
    error: str | None = None
    diagnostics: list[str] = field(default_factory=list)


def build_context_options(session: AccountSession) -> dict[str, object]:
    """Build isolated Playwright BrowserContext options with optional proxy and cookies."""
    options: dict[str, object] = {
        "viewport": {"width": 1366, "height": 768},
        "ignore_https_errors": False,
    }
    if session.storage_state_path.exists():
        options["storage_state"] = str(session.storage_state_path)
    if session.proxy_url:
        options["proxy"] = {"server": session.proxy_url}
    return options


async def run_with_retries(
    session: AccountSession,
    action: Callable[[AccountSession], Awaitable[str | None]],
    notify: Callable[[str], Awaitable[None]] | None = None,
    base_delay_sec: float = 1.5,
) -> SlotCheckResult:
    """Execute an async booking check with exponential backoff and optional Telegram alert."""
    diagnostics: list[str] = []
    last_error: str | None = None

    for attempt in range(1, session.max_retries + 1):
        try:
            slot = await action(session)
            if slot is None:
                return SlotCheckResult(
                    account_id=session.account_id,
                    slot_found=None,
                    booked=False,
                    attempts=attempt,
                    diagnostics=diagnostics,
                )

            if notify is not None:
                await notify(f"[{session.account_id}] Booked slot: {slot}")
            return SlotCheckResult(
                account_id=session.account_id,
                slot_found=slot,
                booked=True,
                attempts=attempt,
                diagnostics=diagnostics,
            )
        except Exception as exc:  # noqa: BLE001 - worker isolates per-account failures
            last_error = f"{type(exc).__name__}: {exc}"
            diagnostics.append(f"attempt {attempt}: {last_error}")
            logger.warning("Account %s failed attempt %d: %s", session.account_id, attempt, last_error)
            if attempt < session.max_retries:
                await asyncio.sleep(base_delay_sec * (2 ** (attempt - 1)))

    if notify is not None:
        await notify(f"[{session.account_id}] Failed after {session.max_retries} attempts: {last_error}")
    return SlotCheckResult(
        account_id=session.account_id,
        slot_found=None,
        booked=False,
        attempts=session.max_retries,
        error=last_error,
        diagnostics=diagnostics,
    )


async def run_batch(
    sessions: list[AccountSession],
    action: Callable[[AccountSession], Awaitable[str | None]],
    notify: Callable[[str], Awaitable[None]] | None = None,
    max_concurrency: int = 3,
    base_delay_sec: float = 1.5,
) -> list[SlotCheckResult]:
    """Run multiple isolated account workers concurrently up to max_concurrency."""
    semaphore = asyncio.Semaphore(max_concurrency)

    async def _guarded(session: AccountSession) -> SlotCheckResult:
        async with semaphore:
            return await run_with_retries(
                session=session,
                action=action,
                notify=notify,
                base_delay_sec=base_delay_sec,
            )

    return list(await asyncio.gather(*(_guarded(s) for s in sessions)))
