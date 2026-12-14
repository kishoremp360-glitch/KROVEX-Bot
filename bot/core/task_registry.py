"""Centralized Background Task Registry to prevent duplicate workers and ensure clean shutdown."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Coroutine, Dict, Optional

from bot.utils.logger import get_logger

logger = get_logger("death_bot.core.task_registry")


class TaskRegistry:
    """Manages named background asyncio tasks with duplicate-worker protection."""

    def __init__(self) -> None:
        self._tasks: Dict[str, asyncio.Task] = {}
        self._errors: Dict[str, str] = {}

    def start_task(
        self,
        name: str,
        coro_factory: Callable[[], Coroutine[Any, Any, Any]],
    ) -> Optional[asyncio.Task]:
        """Start a named task if not already running; returns None if already active."""
        existing = self._tasks.get(name)
        if existing is not None and not existing.done():
            logger.debug("Task '%s' is already running; skipping duplicate start.", name)
            return None

        task = asyncio.create_task(coro_factory(), name=f"krovex:{name}")
        self._tasks[name] = task

        def _on_done(done_task: asyncio.Task) -> None:
            if done_task.cancelled():
                return
            exc = done_task.exception()
            if exc is not None:
                self._errors[name] = f"{type(exc).__name__}: {exc}"
                logger.error("Managed task '%s' crashed: %s", name, exc, exc_info=exc)

        task.add_done_callback(_on_done)
        return task

    def is_running(self, name: str) -> bool:
        t = self._tasks.get(name)
        return t is not None and not t.done()

    def get_status(self) -> Dict[str, Dict[str, Any]]:
        status: Dict[str, Dict[str, Any]] = {}
        for name, task in self._tasks.items():
            status[name] = {
                "running": not task.done(),
                "cancelled": task.cancelled(),
                "last_error": self._errors.get(name),
            }
        return status

    async def cancel_all(self, timeout: float = 5.0) -> None:
        """Cancel all active managed tasks cleanly during bot shutdown."""
        active = [t for t in self._tasks.values() if not t.done()]
        for task in active:
            task.cancel()
        if active:
            await asyncio.wait(active, timeout=timeout)
