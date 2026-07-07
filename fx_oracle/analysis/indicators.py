"""Pure-Python technical indicators.

All functions accept lists of :class:`~fx_oracle.data.models.Candle` (or bare
float lists where specified) and return equal-length ``list[float | None]``.
``None`` denotes "insufficient data at this bar".
"""
from __future__ import annotations

from typing import Sequence

from fx_oracle.data.models import Candle


# --------------------------------------------------------------------- helpers
def _closes(candles: Sequence[Candle]) -> list[float]:
    return [c.close for c in candles]


def _highs(candles: Sequence[Candle]) -> list[float]:
    return [c.high for c in candles]


def _lows(candles: Sequence[Candle]) -> list[float]:
    return [c.low for c in candles]


# --------------------------------------------------------------------- SMA / EMA
def sma(values: Sequence[float], period: int) -> list[float | None]:
    """Simple moving average."""
    if period <= 0:
        raise ValueError("period must be > 0")
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    window_sum = sum(values[:period])
    out[period - 1] = window_sum / period
    for i in range(period, len(values)):
        window_sum += values[i] - values[i - period]
        out[i] = window_sum / period
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    """Exponential moving average (seeded with SMA of first `period` values)."""
    if period <= 0:
        raise ValueError("period must be > 0")
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    k = 2.0 / (period + 1)
    prev = seed
    for i in range(period, len(values)):
        prev = (values[i] - prev) * k + prev
        out[i] = prev
    return out


# --------------------------------------------------------------------- RSI
def rsi(values: Sequence[float], period: int = 14) -> list[float | None]:
    """Wilder's RSI."""
    out: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = values[i] - values[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_gain = gains / period
    avg_loss = losses / period
    rs = (avg_gain / avg_loss) if avg_loss > 0 else float("inf")
    out[period] = 100 - 100 / (1 + rs) if avg_loss > 0 else 100.0
    for i in range(period + 1, len(values)):
        d = values[i] - values[i - 1]
        gain = max(d, 0)
        loss = max(-d, 0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            out[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            out[i] = 100 - 100 / (1 + rs)
    return out


# --------------------------------------------------------------------- MACD
def macd(values: Sequence[float], fast: int = 12, slow: int = 26,
         signal: int = 9) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Return (macd_line, signal_line, histogram)."""
    ema_fast = ema(values, fast)
    ema_slow = ema(values, slow)
    macd_line: list[float | None] = [
        (f - s) if (f is not None and s is not None) else None
        for f, s in zip(ema_fast, ema_slow)
    ]
    # signal on defined portion of macd_line
    defined = [v for v in macd_line if v is not None]
    if len(defined) < signal:
        return macd_line, [None] * len(values), [None] * len(values)
    start = next(i for i, v in enumerate(macd_line) if v is not None)
    sig_partial = ema(defined, signal)
    signal_line: list[float | None] = [None] * len(values)
    for i, val in enumerate(sig_partial):
        if val is not None:
            signal_line[start + i] = val
    hist: list[float | None] = [
        (m - s) if (m is not None and s is not None) else None
        for m, s in zip(macd_line, signal_line)
    ]
    return macd_line, signal_line, hist


# --------------------------------------------------------------------- ATR
def atr(candles: Sequence[Candle], period: int = 14) -> list[float | None]:
    """Wilder's ATR."""
    n = len(candles)
    out: list[float | None] = [None] * n
    if n < period + 1:
        return out
    trs: list[float] = [0.0]
    for i in range(1, n):
        h = candles[i].high
        lo = candles[i].low
        pc = candles[i - 1].close
        trs.append(max(h - lo, abs(h - pc), abs(lo - pc)))
    first = sum(trs[1:period + 1]) / period
    out[period] = first
    prev = first
    for i in range(period + 1, n):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i] = prev
    return out


# --------------------------------------------------------------------- Bollinger
def bollinger(values: Sequence[float], period: int = 20,
              mult: float = 2.0) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Return (middle, upper, lower)."""
    mid = sma(values, period)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for i in range(period - 1, len(values)):
        window = values[i - period + 1:i + 1]
        m = sum(window) / period
        var = sum((x - m) ** 2 for x in window) / period
        std = var ** 0.5
        upper[i] = m + mult * std
        lower[i] = m - mult * std
    return mid, upper, lower


# --------------------------------------------------------------------- Stochastic
def stochastic(candles: Sequence[Candle], k_period: int = 14,
               d_period: int = 3) -> tuple[list[float | None], list[float | None]]:
    """Return (%K, %D)."""
    n = len(candles)
    k: list[float | None] = [None] * n
    for i in range(k_period - 1, n):
        window = candles[i - k_period + 1:i + 1]
        hh = max(c.high for c in window)
        ll = min(c.low for c in window)
        close = candles[i].close
        if hh - ll == 0:
            k[i] = 50.0
        else:
            k[i] = (close - ll) / (hh - ll) * 100
    # SMA of %K for %D
    d_series: list[float | None] = [None] * n
    valid: list[float] = []
    for i, v in enumerate(k):
        if v is None:
            valid = []
            continue
        valid.append(v)
        if len(valid) >= d_period:
            d_series[i] = sum(valid[-d_period:]) / d_period
    return k, d_series


# --------------------------------------------------------------------- ADX
def adx(candles: Sequence[Candle], period: int = 14) -> list[float | None]:
    """Wilder's ADX."""
    n = len(candles)
    out: list[float | None] = [None] * n
    if n < period * 2:
        return out
    tr: list[float] = [0.0]
    plus_dm: list[float] = [0.0]
    minus_dm: list[float] = [0.0]
    for i in range(1, n):
        up = candles[i].high - candles[i - 1].high
        down = candles[i - 1].low - candles[i].low
        plus_dm.append(up if (up > down and up > 0) else 0.0)
        minus_dm.append(down if (down > up and down > 0) else 0.0)
        h, lo, pc = candles[i].high, candles[i].low, candles[i - 1].close
        tr.append(max(h - lo, abs(h - pc), abs(lo - pc)))

    def _smooth(arr: list[float]) -> list[float | None]:
        s: list[float | None] = [None] * n
        first = sum(arr[1:period + 1])
        s[period] = first
        prev = first
        for i in range(period + 1, n):
            prev = prev - (prev / period) + arr[i]
            s[i] = prev
        return s

    tr_s = _smooth(tr)
    plus_s = _smooth(plus_dm)
    minus_s = _smooth(minus_dm)

    dx: list[float | None] = [None] * n
    for i in range(period, n):
        t = tr_s[i]
        p = plus_s[i]
        m = minus_s[i]
        if t and t > 0 and p is not None and m is not None:
            plus_di = 100 * p / t
            minus_di = 100 * m / t
            denom = plus_di + minus_di
            dx[i] = 100 * abs(plus_di - minus_di) / denom if denom > 0 else 0.0

    # ADX = smoothed DX (Wilder)
    valid_start = next((i for i, v in enumerate(dx) if v is not None), None)
    if valid_start is None or valid_start + period > n:
        return out
    seed = sum(v for v in dx[valid_start:valid_start + period] if v is not None) / period
    out[valid_start + period - 1] = seed
    prev = seed
    for i in range(valid_start + period, n):
        v = dx[i]
        if v is None:
            continue
        prev = (prev * (period - 1) + v) / period
        out[i] = prev
    return out


# --------------------------------------------------------------------- convenience
def indicator_snapshot(candles: Sequence[Candle]) -> dict[str, float | None]:
    """Compute the latest value of a curated set of indicators."""
    closes = _closes(candles)
    if not candles:
        return {}
    rsi_series = rsi(closes, 14)
    macd_line, sig_line, hist = macd(closes)
    atr_series = atr(candles, 14)
    st_k, st_d = stochastic(candles)
    adx_series = adx(candles, 14)
    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    ema200 = ema(closes, 200)
    return {
        "close": closes[-1],
        "rsi": rsi_series[-1],
        "macd": macd_line[-1],
        "macd_signal": sig_line[-1],
        "macd_hist": hist[-1],
        "atr": atr_series[-1],
        "stoch_k": st_k[-1],
        "stoch_d": st_d[-1],
        "adx": adx_series[-1],
        "ema20": ema20[-1],
        "ema50": ema50[-1],
        "ema200": ema200[-1],
    }
