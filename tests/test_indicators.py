"""Tests for pure-Python indicators."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fx_oracle.analysis.indicators import (adx, atr, bollinger, ema,
                                            macd, rsi, sma, stochastic)
from fx_oracle.data.models import Candle


def _series(values):
    now = datetime.now(tz=timezone.utc)
    return [Candle(timestamp=now + timedelta(minutes=i), open=v, high=v + 1,
                   low=v - 1, close=v, volume=0) for i, v in enumerate(values)]


def test_sma_basic():
    values = [1, 2, 3, 4, 5]
    out = sma(values, 3)
    assert out[:2] == [None, None]
    assert out[2] == 2.0
    assert out[3] == 3.0
    assert out[4] == 4.0


def test_sma_all_none_when_short():
    assert sma([1, 2], 5) == [None, None]


def test_ema_seeded():
    values = list(range(1, 21))
    out = ema(values, 5)
    # first 4 None, then values
    assert out[3] is None
    assert out[4] is not None
    # EMA should be monotonically increasing on strictly increasing input
    defined = [v for v in out if v is not None]
    assert defined == sorted(defined)


def test_rsi_all_gains_returns_100():
    values = list(range(1, 20))
    r = rsi(values, 14)
    assert r[-1] == 100.0


def test_rsi_range():
    values = [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2]
    r = rsi(values, 14)
    assert 0 <= r[-1] <= 100


def test_macd_returns_matching_length():
    values = list(range(1, 60))
    m, s, h = macd(values)
    assert len(m) == len(s) == len(h) == len(values)


def test_atr_positive():
    candles = _series([1.0 + 0.01 * i for i in range(60)])
    a = atr(candles, 14)
    defined = [v for v in a if v is not None]
    assert defined
    assert all(v > 0 for v in defined)


def test_bollinger_bands_ordered():
    values = [i + (i % 3) for i in range(40)]
    mid, upper, lower = bollinger(values, 20)
    assert upper[-1] > mid[-1] > lower[-1]


def test_stochastic_within_range():
    candles = _series([1.0 + (i % 5) * 0.01 for i in range(30)])
    k, d = stochastic(candles)
    valid_k = [v for v in k if v is not None]
    assert valid_k
    assert all(0.0 <= v <= 100.0 for v in valid_k)


def test_adx_defined_after_enough_bars():
    candles = _series([1.0 + 0.005 * i for i in range(60)])
    a = adx(candles, 14)
    assert any(v is not None for v in a)
