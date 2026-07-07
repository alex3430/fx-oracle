"""Provider response schema + robust parser."""
from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator


DIRECTIONS = {"BUY", "SELL", "NEUTRAL"}

RESPONSE_SCHEMA_INSTRUCTIONS = """You MUST respond with a single JSON object and NOTHING ELSE.
No prose before or after. No markdown fences. No commentary.
Schema:
{
  "direction": "BUY" | "SELL" | "NEUTRAL",
  "confidence": integer 0..100,
  "reasoning": "short human-readable rationale, <= 400 chars",
  "entry_zone": [low_price, high_price] or null,
  "stop_loss": number or null,
  "take_profit": number or null
}
Only output valid JSON. Do not include any keys not listed above."""


class ProviderSignal(BaseModel):
    """Normalised signal returned by an AI provider."""

    provider: str
    direction: str = "NEUTRAL"
    confidence: float = 0.0
    reasoning: str = ""
    entry_zone: list[float] | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    latency_ms: float = 0.0
    ok: bool = True
    error: str | None = None
    raw: str | None = None

    @field_validator("direction")
    @classmethod
    def _valid_dir(cls, v: str) -> str:
        u = (v or "").upper().strip()
        if u not in DIRECTIONS:
            return "NEUTRAL"
        return u

    @field_validator("confidence")
    @classmethod
    def _valid_conf(cls, v: float) -> float:
        try:
            f = float(v)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(100.0, f))


_JSON_OBJECT_RE = re.compile(r"\{(?:[^{}]|(?:\{[^{}]*\}))*\}", re.DOTALL)
_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from arbitrary text."""
    if not text:
        return None
    text = text.strip()
    # Direct JSON
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:  # noqa: BLE001
        pass
    # Fenced JSON
    m = _FENCE_RE.search(text)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:  # noqa: BLE001
            pass
    # First balanced-looking object
    for match in _JSON_OBJECT_RE.finditer(text):
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:  # noqa: BLE001
            continue
    return None


def parse_provider_response(provider: str, text: str,
                            latency_ms: float = 0.0) -> ProviderSignal:
    """Parse an LLM response into a :class:`ProviderSignal`.

    Never raises: on failure returns ``ProviderSignal(ok=False, error=...)``.
    """
    obj = _extract_json(text or "")
    if obj is None:
        return ProviderSignal(
            provider=provider, ok=False,
            error="response did not contain valid JSON",
            latency_ms=latency_ms, raw=text[:400] if text else None,
        )
    ez = obj.get("entry_zone")
    if isinstance(ez, list) and len(ez) == 2:
        try:
            ez = [float(ez[0]), float(ez[1])]
            ez.sort()
        except (TypeError, ValueError):
            ez = None
    else:
        ez = None
    try:
        return ProviderSignal(
            provider=provider,
            direction=str(obj.get("direction", "NEUTRAL")),
            confidence=obj.get("confidence", 0),
            reasoning=str(obj.get("reasoning", ""))[:600],
            entry_zone=ez,
            stop_loss=(float(obj["stop_loss"])
                       if obj.get("stop_loss") not in (None, "")
                       else None),
            take_profit=(float(obj["take_profit"])
                         if obj.get("take_profit") not in (None, "")
                         else None),
            latency_ms=latency_ms,
            ok=True,
        )
    except (TypeError, ValueError) as exc:
        return ProviderSignal(
            provider=provider, ok=False,
            error=f"schema violation: {exc}",
            latency_ms=latency_ms, raw=text[:400] if text else None,
        )


def build_system_prompt() -> str:
    """The instruction block sent as the ``system`` role."""
    return (
        "You are a senior institutional Forex analyst. Given a structured "
        "market snapshot (multi-timeframe trend, indicators, price action, "
        "market structure), produce a concise directional signal.\n\n"
        + RESPONSE_SCHEMA_INSTRUCTIONS
    )


def build_user_prompt(context_text: str) -> str:
    """Compose the user-role message."""
    return (
        "Analyze the following market snapshot and output your JSON signal.\n\n"
        f"{context_text}\n\n"
        "Remember: JSON ONLY, no prose, matching the schema exactly."
    )
