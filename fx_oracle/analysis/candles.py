"""Candlestick-pattern detection.

Return the dominant recent pattern name or ``None``.
Recognised: engulfing (bull/bear), pin bar (bull/bear), doji, inside bar,
morning star, evening star.
"""
from __future__ import annotations

from typing import Sequence

from fx_oracle.data.models import Candle


def _is_doji(c: Candle, factor: float = 0.1) -> bool:
    rng = c.range()
    if rng <= 0:
        return True
    return c.body() <= rng * factor


def _is_pin_bar(c: Candle) -> str | None:
    rng = c.range()
    if rng <= 0:
        return None
    body = c.body()
    upper = c.high - max(c.open, c.close)
    lower = min(c.open, c.close) - c.low
    if body <= rng * 0.35 and lower >= rng * 0.55 and upper <= rng * 0.2:
        return "bullish_pin_bar"
    if body <= rng * 0.35 and upper >= rng * 0.55 and lower <= rng * 0.2:
        return "bearish_pin_bar"
    return None


def _is_engulfing(prev: Candle, cur: Candle) -> str | None:
    if cur.is_bull() and prev.is_bear():
        if cur.close >= prev.open and cur.open <= prev.close:
            return "bullish_engulfing"
    if cur.is_bear() and prev.is_bull():
        if cur.close <= prev.open and cur.open >= prev.close:
            return "bearish_engulfing"
    return None


def _is_inside_bar(prev: Candle, cur: Candle) -> bool:
    return cur.high <= prev.high and cur.low >= prev.low


def _is_morning_star(a: Candle, b: Candle, c: Candle) -> bool:
    return (a.is_bear() and a.body() > a.range() * 0.5
            and b.body() < b.range() * 0.3
            and c.is_bull() and c.close > (a.open + a.close) / 2)


def _is_evening_star(a: Candle, b: Candle, c: Candle) -> bool:
    return (a.is_bull() and a.body() > a.range() * 0.5
            and b.body() < b.range() * 0.3
            and c.is_bear() and c.close < (a.open + a.close) / 2)


def detect_pattern(candles: Sequence[Candle]) -> str | None:
    """Return the dominant pattern name (looking at the last few bars)."""
    if len(candles) < 3:
        return None
    a, b, c = candles[-3], candles[-2], candles[-1]

    if _is_morning_star(a, b, c):
        return "morning_star"
    if _is_evening_star(a, b, c):
        return "evening_star"

    eng = _is_engulfing(b, c)
    if eng:
        return eng

    pin = _is_pin_bar(c)
    if pin:
        return pin

    if _is_inside_bar(b, c):
        return "inside_bar"

    if _is_doji(c):
        return "doji"

    return None
