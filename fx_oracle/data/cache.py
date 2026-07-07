"""Simple in-memory TTL cache keyed by (pair, timeframe)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any


@dataclass
class _Entry:
    value: Any
    expires_at: float


class TTLCache:
    """Thread-unsafe (single-loop) TTL cache."""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], _Entry] = {}

    def get(self, pair: str, timeframe: str) -> Any | None:
        key = (pair.upper(), timeframe.upper())
        entry = self._items.get(key)
        if entry is None:
            return None
        if entry.expires_at < time.time():
            self._items.pop(key, None)
            return None
        return entry.value

    def set(self, pair: str, timeframe: str, value: Any, ttl_seconds: int) -> None:
        key = (pair.upper(), timeframe.upper())
        self._items[key] = _Entry(value=value, expires_at=time.time() + max(1, ttl_seconds))

    def clear(self) -> None:
        self._items.clear()


_GLOBAL_CACHE = TTLCache()


def global_cache() -> TTLCache:
    return _GLOBAL_CACHE
