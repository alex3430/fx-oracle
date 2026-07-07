"""Time / session utilities."""
from __future__ import annotations

from datetime import datetime, timezone

TIMEFRAME_MINUTES: dict[str, int] = {
    "M1": 1, "M5": 5, "M15": 15, "M30": 30,
    "H1": 60, "H2": 120, "H4": 240,
    "D1": 1440, "W1": 10080,
}


def parse_timeframe(tf: str) -> int:
    """Return the timeframe in minutes. Raises ``ValueError`` if unknown."""
    key = tf.upper().strip()
    if key not in TIMEFRAME_MINUTES:
        raise ValueError(f"Unknown timeframe: {tf}")
    return TIMEFRAME_MINUTES[key]


def timeframe_seconds(tf: str) -> int:
    return parse_timeframe(tf) * 60


def is_valid_timeframe(tf: str) -> bool:
    return tf.upper() in TIMEFRAME_MINUTES


def utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def active_session(now: datetime | None = None) -> str:
    """Return the currently active Forex session name in UTC.

    Rough approximation:
      * Tokyo:  00:00 - 09:00 UTC
      * London: 07:00 - 16:00 UTC
      * NY:     12:00 - 21:00 UTC
    Overlaps report both, e.g. ``"London+NY"``.
    """
    dt = now or utc_now()
    hour = dt.hour
    sessions: list[str] = []
    if 0 <= hour < 9:
        sessions.append("Tokyo")
    if 7 <= hour < 16:
        sessions.append("London")
    if 12 <= hour < 21:
        sessions.append("NY")
    if not sessions:
        return "Off-Hours"
    return "+".join(sessions)


def pip_size(pair: str) -> float:
    """Return one pip's price value for the given FX pair."""
    pair_u = pair.upper()
    if "JPY" in pair_u:
        return 0.01
    return 0.0001
