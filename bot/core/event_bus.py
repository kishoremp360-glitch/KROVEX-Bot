"""Centralized, error-isolated typed EventBus for KROVEX."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
import inspect
from typing import Any, Callable, Coroutine, Dict, List, Optional
import uuid

from bot.utils.logger import get_logger

logger = get_logger("death_bot.core.event_bus")

EventListener = Callable[["KrovexEvent"], Any]


@dataclass(frozen=True)
class KrovexEvent:
    """Typed internal event payload with correlation tracking and guild isolation."""

    event_type: str
    guild_id: Optional[int] = None
    payload: Dict[str, Any] = field(default_factory=dict)
    actor_id: Optional[int] = None
    target_id: Optional[int] = None
    correlation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    idempotency_key: Optional[str] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class EventBus:
    """Bounded, error-isolated async event bus with deduplication."""

    def __init__(self, *, max_seen_keys: int = 2048, listener_timeout: float = 10.0) -> None:
        self._listeners: Dict[str, List[EventListener]] = {}
        self._seen_keys: OrderedDict[str, float] = OrderedDict()
        self._max_seen_keys = max(64, int(max_seen_keys))
        self._listener_timeout = float(listener_timeout)
        self._emitted_count = 0
        self._error_count = 0

    def subscribe(self, event_type: str, listener: EventListener) -> None:
        bucket = self._listeners.setdefault(event_type, [])
        if listener not in bucket:
            bucket.append(listener)

    def unsubscribe(self, event_type: str, listener: EventListener) -> None:
        bucket = self._listeners.get(event_type)
        if bucket and listener in bucket:
            bucket.remove(listener)

    def _is_duplicate(self, key: Optional[str]) -> bool:
        if not key:
            return False
        if key in self._seen_keys:
            return True
        self._seen_keys[key] = datetime.now(timezone.utc).timestamp()
        while len(self._seen_keys) > self._max_seen_keys:
            self._seen_keys.popitem(last=False)
        return False

    async def emit(self, event: KrovexEvent) -> int:
        """Dispatch event to matching and wildcard ('*') listeners with error isolation."""
        if self._is_duplicate(event.idempotency_key):
            return 0

        self._emitted_count += 1
        targets = list(self._listeners.get(event.event_type, [])) + list(self._listeners.get("*", []))
        delivered = 0
        for listener in targets:
            try:
                res = listener(event)
                if inspect.isawaitable(res):
                    await asyncio.wait_for(res, timeout=self._listener_timeout)
                delivered += 1
            except asyncio.CancelledError:
                raise
            except Exception:
                self._error_count += 1
                logger.exception(
                    "EventBus listener failed for event=%s corr=%s",
                    event.event_type,
                    event.correlation_id,
                )
        return delivered

    def get_metrics(self) -> Dict[str, int]:
        return {
            "emitted": self._emitted_count,
            "errors": self._error_count,
            "event_types": len(self._listeners),
        }
