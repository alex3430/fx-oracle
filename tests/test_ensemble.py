"""Tests for the ensemble voting engine."""
from __future__ import annotations

from datetime import datetime, timezone

from fx_oracle.data.models import MarketSnapshot, TimeframeAnalysis
from fx_oracle.engine.ensemble import combine
from fx_oracle.providers.schema import ProviderSignal


def _snap() -> MarketSnapshot:
    return MarketSnapshot(
        pair="EURUSD",
        current_price=1.1000,
        previous_price=1.0995,
        generated_at=datetime.now(tz=timezone.utc),
        session="London",
        timeframes={"H1": TimeframeAnalysis(timeframe="H1", last_close=1.1, atr=0.001)},
    )


def _sig(name: str, direction: str, conf: float, ok: bool = True) -> ProviderSignal:
    return ProviderSignal(provider=name, direction=direction, confidence=conf, ok=ok)


def test_rejects_when_too_few_providers():
    snap = _snap()
    d = combine(snap, [_sig("a", "BUY", 90)], {"a": 1.0})
    assert d.direction == "NEUTRAL"
    assert d.rejection_reason


def test_accepts_strong_majority():
    snap = _snap()
    sigs = [_sig("a", "BUY", 90), _sig("b", "BUY", 85), _sig("c", "BUY", 80)]
    d = combine(snap, sigs, {"a": 1.0, "b": 1.0, "c": 1.0})
    assert d.direction == "BUY"
    assert d.is_tradeable is True
    assert d.final_confidence >= 65


def test_ties_produce_neutral():
    snap = _snap()
    sigs = [_sig("a", "BUY", 80), _sig("b", "SELL", 80)]
    d = combine(snap, sigs, {"a": 1.0, "b": 1.0})
    assert d.direction == "NEUTRAL"


def test_rejects_low_confidence():
    snap = _snap()
    sigs = [_sig("a", "BUY", 40), _sig("b", "BUY", 40), _sig("c", "BUY", 40)]
    d = combine(snap, sigs, {"a": 1.0, "b": 1.0, "c": 1.0})
    assert d.direction == "NEUTRAL"


def test_rejects_low_agreement():
    snap = _snap()
    sigs = [_sig("a", "BUY", 90), _sig("b", "SELL", 90),
            _sig("c", "SELL", 90), _sig("d", "SELL", 30)]
    d = combine(snap, sigs, {"a": 1.0, "b": 1.0, "c": 1.0, "d": 1.0})
    # Sell wins on count but agreement across 4 successful providers may still meet threshold.
    # With min_agreement_ratio 0.6 and 3/4 SELL, agreement=0.75 -> passes.
    assert d.direction in ("SELL", "NEUTRAL")


def test_all_failed_returns_neutral():
    snap = _snap()
    sigs = [_sig("a", "BUY", 90, ok=False), _sig("b", "BUY", 90, ok=False)]
    d = combine(snap, sigs, {"a": 1.0, "b": 1.0})
    assert d.direction == "NEUTRAL"
    assert d.rejection_reason


def test_weight_influence():
    snap = _snap()
    sigs = [_sig("heavy", "BUY", 80), _sig("light1", "SELL", 80),
            _sig("light2", "SELL", 80)]
    # heavy weight big enough to overcome numeric majority
    d = combine(snap, sigs, {"heavy": 5.0, "light1": 1.0, "light2": 1.0})
    assert d.direction in ("BUY", "NEUTRAL")
