"""Compose per-timeframe analyses into a :class:`MarketSnapshot`.

Also produces a compact textual context block that is safe to embed into
AI prompts (token-efficient, no chart images required).
"""
from __future__ import annotations

import json
from typing import Sequence

from fx_oracle.analysis.candles import detect_pattern
from fx_oracle.analysis.indicators import adx, indicator_snapshot
from fx_oracle.analysis.momentum import momentum_state
from fx_oracle.analysis.structure import detect_bos_choch, support_resistance
from fx_oracle.analysis.trend import classify_trend
from fx_oracle.analysis.volatility import classify_volatility
from fx_oracle.data.models import Candle, MarketSnapshot, TimeframeAnalysis
from fx_oracle.settings import get_settings
from fx_oracle.utils.timeutil import active_session, utc_now


def analyze_timeframe(timeframe: str, candles: Sequence[Candle]) -> TimeframeAnalysis:
    """Compute an analysis object for a single timeframe."""
    if not candles:
        return TimeframeAnalysis(timeframe=timeframe, last_close=0.0)

    snap = indicator_snapshot(candles)
    trend_label, trend_strength = classify_trend(candles)
    momentum, macd_state = momentum_state(candles)
    vol_regime, atr_val = classify_volatility(candles)
    pattern = detect_pattern(candles)
    lookback = get_settings().risk.structure_lookback
    supports, resistances = support_resistance(candles, lookback=lookback)
    bos, choch = detect_bos_choch(candles)
    adx_series = adx(candles, 14)

    return TimeframeAnalysis(
        timeframe=timeframe,
        last_close=candles[-1].close,
        trend_label=trend_label,
        trend_strength=trend_strength,
        rsi=snap.get("rsi"),
        macd_state=macd_state,
        stochastic=snap.get("stoch_k"),
        adx=adx_series[-1] if adx_series else None,
        atr=atr_val,
        volatility_regime=vol_regime,
        pattern=pattern,
        momentum_score=momentum,
        supports=supports,
        resistances=resistances,
        bos=bos,
        choch=choch,
    )


def build_snapshot(pair: str, candles_by_tf: dict[str, list[Candle]]) -> MarketSnapshot:
    """Compose a :class:`MarketSnapshot` from per-timeframe candles."""
    tf_analyses: dict[str, TimeframeAnalysis] = {}
    current_price = 0.0
    previous_price: float | None = None

    # Prefer M5/M15 for "current price"
    for tf in ("M1", "M5", "M15", "H1", "H4", "D1"):
        if tf in candles_by_tf and candles_by_tf[tf]:
            candles = candles_by_tf[tf]
            current_price = candles[-1].close
            previous_price = candles[-2].close if len(candles) > 1 else None
            break

    for tf, candles in candles_by_tf.items():
        tf_analyses[tf] = analyze_timeframe(tf, candles)

    snapshot = MarketSnapshot(
        pair=pair.upper(),
        current_price=current_price,
        previous_price=previous_price,
        generated_at=utc_now(),
        session=active_session(),
        timeframes=tf_analyses,
    )
    snapshot.context_text = format_context(snapshot)
    return snapshot


def format_context(snapshot: MarketSnapshot) -> str:
    """Produce a compact human/AI-readable summary."""
    lines: list[str] = [
        f"Pair: {snapshot.pair}",
        f"Current price: {snapshot.current_price:.5f}",
        f"Session: {snapshot.session}",
        f"Generated at (UTC): {snapshot.generated_at.isoformat()}",
        "",
        "Per-Timeframe Analysis:",
    ]
    for tf, a in snapshot.timeframes.items():
        rsi_s = f"{a.rsi:.1f}" if a.rsi is not None else "n/a"
        adx_s = f"{a.adx:.1f}" if a.adx is not None else "n/a"
        atr_s = f"{a.atr:.5f}" if a.atr is not None else "n/a"
        sup = ", ".join(f"{s.price:.5f}" for s in a.supports[:3]) or "-"
        res = ", ".join(f"{r.price:.5f}" for r in a.resistances[:3]) or "-"
        lines.append(
            f"  [{tf}] trend={a.trend_label}({a.trend_strength:.2f}) "
            f"rsi={rsi_s} macd={a.macd_state} adx={adx_s} atr={atr_s} "
            f"vol={a.volatility_regime} pattern={a.pattern or '-'} "
            f"bos={a.bos} choch={a.choch}"
        )
        lines.append(f"        supports: {sup}")
        lines.append(f"        resistances: {res}")
    lines.append("")
    lines.append("Structured JSON:")
    lines.append(json.dumps(snapshot.to_prompt_dict(), separators=(",", ":")))
    return "\n".join(lines)
