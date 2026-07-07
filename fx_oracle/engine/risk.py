"""Trade-plan / risk module.

Given a direction and the market snapshot, compute entry zone (around
current price), stop-loss (beyond opposing structure, min ATR distance),
and take-profit (next structural level, respecting min R:R).
"""
from __future__ import annotations

from statistics import median
from typing import Sequence

from fx_oracle.engine.decision import TradePlan
from fx_oracle.data.models import MarketSnapshot
from fx_oracle.providers.schema import ProviderSignal
from fx_oracle.settings import get_settings
from fx_oracle.utils.timeutil import pip_size


def _consensus_number(values: list[float | None]) -> float | None:
    vs = [v for v in values if v is not None]
    if not vs:
        return None
    return float(median(vs))


def _nearest_structure(prices: list[float], reference: float,
                        above: bool) -> float | None:
    if not prices:
        return None
    if above:
        cand = [p for p in prices if p > reference]
        return min(cand) if cand else None
    cand = [p for p in prices if p < reference]
    return max(cand) if cand else None


def build_trade_plan(snapshot: MarketSnapshot, direction: str,
                     agreeing: Sequence[ProviderSignal]) -> TradePlan:
    """Compute the trade plan for BUY/SELL. Returns notes on any constraint failure."""
    cfg = get_settings().risk
    plan = TradePlan()
    notes: list[str] = []

    if direction not in ("BUY", "SELL"):
        return plan

    price = snapshot.current_price
    atr = snapshot.dominant_atr()
    if atr is None or atr <= 0:
        notes.append("ATR unavailable; SL/TP levels omitted.")
        plan.notes = notes
        return plan

    ez_half = atr * cfg.atr_entry_zone_fraction
    plan.entry_low = round(price - ez_half, 6)
    plan.entry_high = round(price + ez_half, 6)

    # Collect structure levels from all analyzed timeframes
    supports: list[float] = []
    resistances: list[float] = []
    for a in snapshot.timeframes.values():
        supports.extend(s.price for s in a.supports)
        resistances.extend(r.price for r in a.resistances)

    # AI-provided consensus levels (only if plausible)
    ai_sls = _consensus_number([s.stop_loss for s in agreeing])
    ai_tps = _consensus_number([s.take_profit for s in agreeing])

    pip = pip_size(snapshot.pair)

    if direction == "BUY":
        struct_sl = _nearest_structure(supports, price, above=False)
        struct_tp = _nearest_structure(resistances, price, above=True)
        sl = struct_sl if struct_sl is not None else (price - cfg.atr_stop_multiplier * atr)
        # Ensure sl is at least atr_stop_multiplier * atr away
        min_sl = price - cfg.atr_stop_multiplier * atr
        sl = min(sl, min_sl)
        if ai_sls is not None and ai_sls < price:
            sl = min(sl, ai_sls)
        tp = struct_tp if struct_tp is not None else (price + cfg.min_risk_reward * (price - sl))
        if ai_tps is not None and ai_tps > price:
            # keep AI TP only if it improves RR
            if (ai_tps - price) > (tp - price):
                tp = ai_tps
        risk = price - sl
        reward = tp - price
    else:  # SELL
        struct_sl = _nearest_structure(resistances, price, above=True)
        struct_tp = _nearest_structure(supports, price, above=False)
        sl = struct_sl if struct_sl is not None else (price + cfg.atr_stop_multiplier * atr)
        min_sl = price + cfg.atr_stop_multiplier * atr
        sl = max(sl, min_sl)
        if ai_sls is not None and ai_sls > price:
            sl = max(sl, ai_sls)
        tp = struct_tp if struct_tp is not None else (price - cfg.min_risk_reward * (sl - price))
        if ai_tps is not None and ai_tps < price:
            if (price - ai_tps) > (price - tp):
                tp = ai_tps
        risk = sl - price
        reward = price - tp

    if risk <= 0:
        notes.append("Stop-loss produced non-positive risk; levels omitted.")
        plan.notes = notes
        return plan

    rr = reward / risk if risk > 0 else 0.0
    if rr < cfg.min_risk_reward:
        notes.append(
            f"Achievable R:R {rr:.2f} < required {cfg.min_risk_reward:.2f}; "
            "adjust TP or skip trade."
        )
        # Still expose the numbers so the UI can show them.

    plan.stop_loss = round(sl, 6)
    plan.take_profit = round(tp, 6)
    plan.risk_pips = round(risk / pip, 1)
    plan.reward_pips = round(reward / pip, 1)
    plan.risk_reward = round(rr, 2)
    plan.notes = notes
    return plan
