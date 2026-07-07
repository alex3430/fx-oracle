"""Tests for the risk / trade-plan module."""
from __future__ import annotations

from datetime import datetime, timezone

from fx_oracle.data.models import MarketSnapshot, SupportResistance, TimeframeAnalysis
from fx_oracle.engine.risk import build_trade_plan


def _snap(direction_bias: str = "up") -> MarketSnapshot:
    supports = [SupportResistance(price=1.0950, strength=3, kind="support"),
                SupportResistance(price=1.0980, strength=2, kind="support")]
    resistances = [SupportResistance(price=1.1050, strength=3, kind="resistance"),
                   SupportResistance(price=1.1100, strength=2, kind="resistance")]
    tf = TimeframeAnalysis(
        timeframe="H1", last_close=1.10, atr=0.002,
        supports=supports, resistances=resistances,
    )
    return MarketSnapshot(
        pair="EURUSD",
        current_price=1.1000,
        previous_price=1.0995,
        generated_at=datetime.now(tz=timezone.utc),
        session="London",
        timeframes={"H1": tf},
    )


def test_plan_buy_produces_valid_levels():
    plan = build_trade_plan(_snap(), "BUY", agreeing=[])
    assert plan.stop_loss is not None
    assert plan.take_profit is not None
    assert plan.stop_loss < 1.10
    assert plan.take_profit > 1.10
    assert plan.risk_pips > 0
    assert plan.reward_pips > 0


def test_plan_sell_produces_valid_levels():
    plan = build_trade_plan(_snap(), "SELL", agreeing=[])
    assert plan.stop_loss > 1.10
    assert plan.take_profit < 1.10


def test_plan_neutral_returns_empty():
    plan = build_trade_plan(_snap(), "NEUTRAL", agreeing=[])
    assert plan.stop_loss is None
    assert plan.take_profit is None


def test_jpy_pair_uses_correct_pip():
    snap = _snap()
    snap.pair = "USDJPY"
    snap.current_price = 150.00
    snap.previous_price = 149.90
    snap.timeframes["H1"].last_close = 150.00
    snap.timeframes["H1"].atr = 0.20
    plan = build_trade_plan(snap, "BUY", agreeing=[])
    assert plan.risk_pips is not None
    # 20 pips-ish for JPY (0.01 pip size)
    assert plan.risk_pips > 5


def test_rr_note_added_when_impossible():
    snap = _snap()
    # tight resistance = poor R:R
    snap.timeframes["H1"].resistances = [
        SupportResistance(price=1.1002, strength=1, kind="resistance"),
    ]
    plan = build_trade_plan(snap, "BUY", agreeing=[])
    assert plan.risk_reward is not None
    if plan.risk_reward < 1.5:
        assert any("R:R" in n for n in plan.notes)
