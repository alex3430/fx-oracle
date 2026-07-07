"""Final decision data-model."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from fx_oracle.providers.schema import ProviderSignal


class TradePlan(BaseModel):
    """Concrete entry / SL / TP levels."""

    entry_low: float | None = None
    entry_high: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    risk_pips: float | None = None
    reward_pips: float | None = None
    risk_reward: float | None = None
    notes: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """Final ensemble decision."""

    pair: str
    generated_at: datetime
    direction: str = "NEUTRAL"        # BUY / SELL / NEUTRAL
    final_confidence: float = 0.0
    agreement_ratio: float = 0.0
    successful_providers: int = 0
    total_providers: int = 0
    signals: list[ProviderSignal] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None
    plan: TradePlan | None = None
    is_tradeable: bool = False

    def to_public_dict(self) -> dict[str, Any]:
        """Serialise for --json output."""
        return {
            "pair": self.pair,
            "generated_at": self.generated_at.isoformat(),
            "direction": self.direction,
            "final_confidence": round(self.final_confidence, 2),
            "agreement_ratio": round(self.agreement_ratio, 3),
            "successful_providers": self.successful_providers,
            "total_providers": self.total_providers,
            "is_tradeable": self.is_tradeable,
            "rejection_reason": self.rejection_reason,
            "reasons": self.reasons,
            "plan": self.plan.model_dump() if self.plan else None,
            "signals": [s.model_dump(exclude={"raw"}) for s in self.signals],
        }
