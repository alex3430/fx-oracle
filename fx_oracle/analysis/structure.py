"""Market structure detection: swing highs/lows, S/R zones, BOS/CHoCH."""
from __future__ import annotations

from typing import Sequence

from fx_oracle.data.models import Candle, SupportResistance


def find_swing_points(candles: Sequence[Candle], left: int = 2,
                      right: int = 2) -> tuple[list[int], list[int]]:
    """Return (swing_high_indices, swing_low_indices)."""
    highs: list[int] = []
    lows: list[int] = []
    n = len(candles)
    for i in range(left, n - right):
        window = candles[i - left:i + right + 1]
        c = candles[i]
        if c.high == max(w.high for w in window) and c.high > candles[i - 1].high:
            highs.append(i)
        if c.low == min(w.low for w in window) and c.low < candles[i - 1].low:
            lows.append(i)
    return highs, lows


def _cluster(prices: list[float], tolerance: float) -> list[tuple[float, int]]:
    """Cluster nearby prices; return (avg_price, count) sorted by count desc."""
    if not prices:
        return []
    sorted_p = sorted(prices)
    clusters: list[list[float]] = [[sorted_p[0]]]
    for p in sorted_p[1:]:
        if abs(p - clusters[-1][-1]) <= tolerance:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    out = [(sum(c) / len(c), len(c)) for c in clusters]
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def support_resistance(candles: Sequence[Candle], lookback: int = 60
                       ) -> tuple[list[SupportResistance], list[SupportResistance]]:
    """Return (supports, resistances) sorted by strength."""
    look = candles[-lookback:] if len(candles) > lookback else list(candles)
    hi_idx, lo_idx = find_swing_points(look)
    highs = [look[i].high for i in hi_idx]
    lows = [look[i].low for i in lo_idx]
    if not highs and not lows:
        return [], []
    price_range = max(c.high for c in look) - min(c.low for c in look)
    tol = max(price_range * 0.001, 1e-6)  # 0.1%

    resistances = [
        SupportResistance(price=p, strength=n, kind="resistance")
        for p, n in _cluster(highs, tol)
    ]
    supports = [
        SupportResistance(price=p, strength=n, kind="support")
        for p, n in _cluster(lows, tol)
    ]
    current = look[-1].close
    supports = [s for s in supports if s.price < current][:5]
    resistances = [r for r in resistances if r.price > current][:5]
    supports.sort(key=lambda x: -x.price)
    resistances.sort(key=lambda x: x.price)
    return supports, resistances


def detect_bos_choch(candles: Sequence[Candle]) -> tuple[bool, bool]:
    """Detect Break Of Structure and Change Of Character over recent swings."""
    hi_idx, lo_idx = find_swing_points(candles)
    if len(hi_idx) < 2 or len(lo_idx) < 2:
        return False, False
    last_close = candles[-1].close
    last_high = candles[hi_idx[-1]].high
    prev_high = candles[hi_idx[-2]].high
    last_low = candles[lo_idx[-1]].low
    prev_low = candles[lo_idx[-2]].low

    bos = last_close > last_high or last_close < last_low
    # Change of character: an up-trending sequence breaking below prev low, or vice versa.
    up_trend = last_high > prev_high and last_low > prev_low
    down_trend = last_high < prev_high and last_low < prev_low
    choch = (up_trend and last_close < prev_low) or (down_trend and last_close > prev_high)
    return bool(bos), bool(choch)
