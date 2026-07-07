"""Ensemble voting engine."""
from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from fx_oracle.data.models import MarketSnapshot
from fx_oracle.engine.decision import Decision
from fx_oracle.engine.risk import build_trade_plan
from fx_oracle.logging_setup import get_logger
from fx_oracle.providers.schema import ProviderSignal
from fx_oracle.settings import get_settings
from fx_oracle.utils.timeutil import utc_now


log = get_logger("engine.ensemble")


def _dedup(lines: list[str], limit: int = 6) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        norm = line.strip()
        low = norm.lower()
        if not norm or low in seen:
            continue
        seen.add(low)
        out.append(norm)
        if len(out) >= limit:
            break
    return out


def combine(snapshot: MarketSnapshot,
            signals: Sequence[ProviderSignal],
            provider_weights: dict[str, float]) -> Decision:
    """Combine provider signals into a final :class:`Decision`."""
    cfg = get_settings().ensemble
    total = len(signals)
    successful = [s for s in signals if s.ok]
    n_success = len(successful)

    decision = Decision(
        pair=snapshot.pair,
        generated_at=utc_now(),
        signals=list(signals),
        successful_providers=n_success,
        total_providers=total,
    )

    # --- Rejection: not enough providers -------------------------------
    if n_success < cfg.min_successful_providers:
        decision.direction = "NEUTRAL"
        decision.rejection_reason = (
            f"Only {n_success}/{total} providers responded "
            f"(min required: {cfg.min_successful_providers})."
        )
        decision.reasons = ["Insufficient provider agreement to trade."]
        return decision

    # --- Weighted vote --------------------------------------------------
    scores: dict[str, float] = defaultdict(float)
    per_direction: dict[str, list[ProviderSignal]] = defaultdict(list)
    for s in successful:
        w = provider_weights.get(s.provider, 1.0)
        scores[s.direction] += w * (s.confidence / 100.0)
        per_direction[s.direction].append(s)

    buy = scores.get("BUY", 0.0)
    sell = scores.get("SELL", 0.0)
    neu = scores.get("NEUTRAL", 0.0)

    log.debug("votes buy=%.3f sell=%.3f neutral=%.3f", buy, sell, neu)

    if buy > sell and buy >= neu:
        winner = "BUY"
    elif sell > buy and sell >= neu:
        winner = "SELL"
    elif buy == sell and buy > neu:
        winner = "NEUTRAL"
        decision.rejection_reason = "Tie between BUY and SELL votes."
    else:
        winner = "NEUTRAL"

    agreeing = per_direction.get(winner, [])
    agreement_ratio = (len(agreeing) / n_success) if n_success else 0.0

    if agreeing:
        total_w = sum(provider_weights.get(s.provider, 1.0) for s in agreeing) or 1.0
        agg_conf = sum(
            provider_weights.get(s.provider, 1.0) * s.confidence
            for s in agreeing
        ) / total_w
    else:
        agg_conf = 0.0

    final_conf = agg_conf * (0.5 + 0.5 * agreement_ratio)

    decision.direction = winner
    decision.agreement_ratio = agreement_ratio
    decision.final_confidence = final_conf

    # --- Rejection rules -----------------------------------------------
    if winner == "NEUTRAL":
        decision.reasons = _dedup(
            [f"{s.provider}: {s.reasoning}" for s in successful if s.reasoning]
        )
        if not decision.rejection_reason:
            decision.rejection_reason = "Providers signalled NEUTRAL."
        return decision

    if agreement_ratio < cfg.min_agreement_ratio:
        decision.direction = "NEUTRAL"
        decision.rejection_reason = (
            f"Agreement ratio {agreement_ratio*100:.0f}% "
            f"< required {cfg.min_agreement_ratio*100:.0f}%."
        )
        decision.reasons = _dedup(
            [f"{s.provider}: {s.reasoning}" for s in agreeing if s.reasoning]
        )
        return decision

    if final_conf < cfg.min_final_confidence:
        decision.direction = "NEUTRAL"
        decision.rejection_reason = (
            f"Final confidence {final_conf:.1f} "
            f"< required {cfg.min_final_confidence:.1f}."
        )
        decision.reasons = _dedup(
            [f"{s.provider}: {s.reasoning}" for s in agreeing if s.reasoning]
        )
        return decision

    # --- Accepted: build reasons & trade plan --------------------------
    ai_reasons = [f"{s.provider}: {s.reasoning}" for s in agreeing if s.reasoning]
    ensemble_line = (
        f"{len(agreeing)}/{n_success} providers agree · "
        f"agreement {agreement_ratio*100:.0f}% · "
        f"weighted confidence {final_conf:.0f}%"
    )
    # local TA summary from dominant TF
    tf_summary: list[str] = []
    for tf in ("H4", "H1", "M15"):
        a = snapshot.timeframes.get(tf)
        if a:
            tf_summary.append(
                f"{tf}: trend={a.trend_label}({a.trend_strength:.2f}), "
                f"macd={a.macd_state}, pattern={a.pattern or '-'}"
            )
            break
    decision.reasons = _dedup(ai_reasons + tf_summary + [ensemble_line])

    decision.plan = build_trade_plan(snapshot, winner, agreeing)
    decision.is_tradeable = True
    return decision
