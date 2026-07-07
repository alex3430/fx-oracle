"""Tests for provider response parsing."""
from __future__ import annotations

from fx_oracle.providers.schema import parse_provider_response


def test_parse_raw_json():
    text = '{"direction":"BUY","confidence":80,"reasoning":"trend up","entry_zone":[1.10,1.11],"stop_loss":1.09,"take_profit":1.13}'
    sig = parse_provider_response("t", text)
    assert sig.ok is True
    assert sig.direction == "BUY"
    assert sig.confidence == 80
    assert sig.entry_zone == [1.10, 1.11]
    assert sig.stop_loss == 1.09


def test_parse_fenced_json():
    text = "Here is my analysis:\n```json\n{\"direction\":\"SELL\",\"confidence\":65}\n```\nRegards."
    sig = parse_provider_response("t", text)
    assert sig.ok is True
    assert sig.direction == "SELL"
    assert sig.confidence == 65


def test_parse_embedded_json():
    text = "I think the answer is {\"direction\":\"NEUTRAL\",\"confidence\":40,\"reasoning\":\"choppy\"} clearly."
    sig = parse_provider_response("t", text)
    assert sig.ok is True
    assert sig.direction == "NEUTRAL"


def test_parse_invalid_returns_ok_false():
    sig = parse_provider_response("t", "no json anywhere here!")
    assert sig.ok is False
    assert sig.error


def test_parse_direction_normalized():
    sig = parse_provider_response("t", '{"direction":"buy","confidence":55}')
    assert sig.direction == "BUY"


def test_parse_unknown_direction_becomes_neutral():
    sig = parse_provider_response("t", '{"direction":"HODL","confidence":90}')
    assert sig.direction == "NEUTRAL"


def test_parse_confidence_clamped():
    sig = parse_provider_response("t", '{"direction":"BUY","confidence":250}')
    assert sig.confidence == 100.0
    sig2 = parse_provider_response("t", '{"direction":"BUY","confidence":-25}')
    assert sig2.confidence == 0.0
