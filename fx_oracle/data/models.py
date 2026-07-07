"""Data models for market snapshots."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Candle(BaseModel):
    """One OHLCV bar."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def range(self) -> float:
        return self.high - self.low

    def body(self) -> float:
        return abs(self.close - self.open)

    def is_bull(self) -> bool:
        return self.close >= self.open

    def is_bear(self) -> bool:
        return self.close < self.open


class SupportResistance(BaseModel):
    """A single S/R level with a strength score."""

    price: float
    strength: int = 1
    kind: str = "unknown"  # "support" | "resistance"


class TimeframeAnalysis(BaseModel):
    """Distilled analysis for a single timeframe."""

    timeframe: str
    last_close: float

    trend_label: str = "sideways"        # up / down / sideways
    trend_strength: float = 0.0          # 0..1

    rsi: float | None = None
    macd_state: str = "flat"             # bullish / bearish / flat
    stochastic: float | None = None
    adx: float | None = None
    atr: float | None = None

    volatility_regime: str = "normal"    # low / normal / high

    pattern: str | None = None           # dominant recent candlestick pattern
    momentum_score: float = 0.0          # -1 .. +1

    supports: list[SupportResistance] = Field(default_factory=list)
    resistances: list[SupportResistance] = Field(default_factory=list)

    bos: bool = False                    # break of structure
    choch: bool = False                  # change of character


class MarketSnapshot(BaseModel):
    """Multi-timeframe market snapshot delivered to AI providers."""

    pair: str
    current_price: float
    previous_price: float | None = None
    generated_at: datetime
    session: str
    timeframes: dict[str, TimeframeAnalysis] = Field(default_factory=dict)
    context_text: str = ""

    def dominant_atr(self) -> float | None:
        """Return the ATR of the highest configured timeframe (fallback: any)."""
        for tf in ("H4", "H1", "M15", "M5", "D1"):
            a = self.timeframes.get(tf)
            if a and a.atr:
                return a.atr
        for a in self.timeframes.values():
            if a.atr:
                return a.atr
        return None

    def to_prompt_dict(self) -> dict[str, Any]:
        """Compact representation for AI-prompt injection."""
        return {
            "pair": self.pair,
            "current_price": self.current_price,
            "session": self.session,
            "generated_at": self.generated_at.isoformat(),
            "timeframes": {
                k: {
                    "trend": v.trend_label,
                    "trend_strength": round(v.trend_strength, 2),
                    "rsi": None if v.rsi is None else round(v.rsi, 2),
                    "macd": v.macd_state,
                    "adx": None if v.adx is None else round(v.adx, 2),
                    "atr": None if v.atr is None else round(v.atr, 6),
                    "volatility": v.volatility_regime,
                    "pattern": v.pattern,
                    "supports": [round(s.price, 6) for s in v.supports[:3]],
                    "resistances": [round(r.price, 6) for r in v.resistances[:3]],
                    "bos": v.bos,
                    "choch": v.choch,
                }
                for k, v in self.timeframes.items()
            },
        }
