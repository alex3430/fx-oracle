"""Trend classification.

Combines EMA stack alignment and swing-point sequence into a single
``(label, strength)`` result where strength is in ``[0, 1]``.
"""
from __future__ import annotations

from typing import Sequence

from fx_oracle.analysis.indicators import ema
from fx_oracle.data.models import Candle


def classify_trend(candles: Sequence[Candle]) -> tuple[str, float]:
    if len(candles) < 60:
        return "sideways", 0.0
    closes = [c.close for c in candles]
    e20 = ema(closes, 20)[-1]
    e50 = ema(closes, 50)[-1]
    e200 = ema(closes, 200)[-1] if len(closes) >= 200 else None
    last = closes[-1]

    if e20 is None or e50 is None:
        return "sideways", 0.0

    score = 0.0
    if last > e20:
        score += 0.25
    else:
        score -= 0.25
    if e20 > e50:
        score += 0.35
    else:
        score -= 0.35
    if e200 is not None:
        if e50 > e200:
            score += 0.25
        else:
            score -= 0.25

    # swing structure over last 20 bars
    highs = [c.high for c in candles[-20:]]
    lows = [c.low for c in candles[-20:]]
    hh = highs.index(max(highs))
    ll = lows.index(min(lows))
    if hh > ll:
        score += 0.15
    else:
        score -= 0.15

    strength = min(1.0, abs(score))
    if score > 0.35:
        return "up", strength
    if score < -0.35:
        return "down", strength
    return "sideways", strength
