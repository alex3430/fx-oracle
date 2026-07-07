"""Momentum scoring from RSI / MACD / Stochastic."""
from __future__ import annotations

from typing import Sequence

from fx_oracle.analysis.indicators import macd, rsi, stochastic
from fx_oracle.data.models import Candle


def momentum_state(candles: Sequence[Candle]) -> tuple[float, str]:
    """Return ``(score in [-1, 1], macd_state)``.

    Positive scores == bullish momentum, negative == bearish.
    """
    closes = [c.close for c in candles]
    r = rsi(closes, 14)[-1]
    macd_line, sig_line, hist = macd(closes)
    ml = macd_line[-1]
    sl = sig_line[-1]
    st_k, st_d = stochastic(candles)
    k = st_k[-1]

    score = 0.0
    if r is not None:
        score += (r - 50) / 50 * 0.4       # -0.4..+0.4
    if ml is not None and sl is not None:
        score += 0.3 if ml > sl else -0.3
    if k is not None:
        score += (k - 50) / 50 * 0.3       # -0.3..+0.3
    score = max(-1.0, min(1.0, score))

    if ml is None or sl is None:
        macd_state = "flat"
    elif ml > sl and (hist[-1] is not None and hist[-1] > 0):
        macd_state = "bullish"
    elif ml < sl and (hist[-1] is not None and hist[-1] < 0):
        macd_state = "bearish"
    else:
        macd_state = "flat"
    return score, macd_state
