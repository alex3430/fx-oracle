"""Volatility regime classification (ATR percentile bands)."""
from __future__ import annotations

from typing import Sequence

from fx_oracle.analysis.indicators import atr
from fx_oracle.data.models import Candle


def classify_volatility(candles: Sequence[Candle], period: int = 14) -> tuple[str, float | None]:
    """Return ``(regime, current_atr)`` where regime is low/normal/high."""
    series = atr(candles, period)
    defined = [v for v in series if v is not None]
    if not defined:
        return "normal", None
    current = defined[-1]
    if len(defined) < 20:
        return "normal", current
    ordered = sorted(defined)
    p25 = ordered[int(len(ordered) * 0.25)]
    p75 = ordered[int(len(ordered) * 0.75)]
    if current <= p25:
        return "low", current
    if current >= p75:
        return "high", current
    return "normal", current
