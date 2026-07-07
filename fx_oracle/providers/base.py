"""Base class for AI providers with health tracking and circuit breaker."""
from __future__ import annotations

import abc
import time
from dataclasses import dataclass, field

import httpx

from fx_oracle.data.models import MarketSnapshot
from fx_oracle.logging_setup import get_logger
from fx_oracle.providers.schema import ProviderSignal
from fx_oracle.settings import ProviderConfig, get_settings


@dataclass
class ProviderHealth:
    """Runtime health telemetry for a provider."""

    online: bool = True
    consecutive_failures: int = 0
    last_error: str | None = None
    last_latency_ms: float = 0.0
    avg_latency_ms: float = 0.0
    total_calls: int = 0
    total_failures: int = 0
    breaker_open_until: float = 0.0
    disabled_reason: str | None = None

    def record_success(self, latency_ms: float) -> None:
        self.online = True
        self.total_calls += 1
        self.consecutive_failures = 0
        self.last_error = None
        self.last_latency_ms = latency_ms
        if self.avg_latency_ms == 0.0:
            self.avg_latency_ms = latency_ms
        else:
            self.avg_latency_ms = 0.7 * self.avg_latency_ms + 0.3 * latency_ms

    def record_failure(self, error: str, latency_ms: float,
                       breaker_threshold: int, breaker_cooldown: float) -> None:
        self.total_calls += 1
        self.total_failures += 1
        self.consecutive_failures += 1
        self.last_error = error[:200]
        self.last_latency_ms = latency_ms
        if self.consecutive_failures >= breaker_threshold:
            self.online = False
            self.breaker_open_until = time.time() + breaker_cooldown
        else:
            self.online = True

    def is_breaker_open(self) -> bool:
        if self.breaker_open_until <= 0:
            return False
        if time.time() >= self.breaker_open_until:
            # cooldown elapsed
            self.breaker_open_until = 0.0
            self.consecutive_failures = 0
            self.online = True
            return False
        return True


class AIProvider(abc.ABC):
    """Abstract base class for AI providers."""

    def __init__(self, config: ProviderConfig, client: httpx.AsyncClient) -> None:
        self.config = config
        self.client = client
        self.health = ProviderHealth()
        self.log = get_logger(f"providers.{config.name}")
        api_key = config.get_api_key()
        if not api_key:
            self.health.online = False
            self.health.disabled_reason = f"missing env var {config.api_key_env}"
        self._api_key = api_key

    # ------------------------------------------------------------------
    @property
    def name(self) -> str:
        return self.config.name

    @property
    def weight(self) -> float:
        return self.config.weight

    @property
    def enabled(self) -> bool:
        return self.config.enabled and self._api_key is not None

    def is_available(self) -> bool:
        return self.enabled and not self.health.is_breaker_open()

    # ------------------------------------------------------------------
    @abc.abstractmethod
    async def _call_model(self, system: str, user: str) -> str:
        """Make the HTTP call and return the raw text response."""
        ...

    async def analyze(self, snapshot: MarketSnapshot) -> ProviderSignal:
        """Run analysis. Never raises - always returns a ProviderSignal."""
        from fx_oracle.providers.schema import (build_system_prompt, build_user_prompt,
                                                parse_provider_response)

        cfg = self.config
        breaker_cfg = get_settings().ensemble

        if not self.enabled:
            return ProviderSignal(
                provider=self.name, ok=False,
                error=self.health.disabled_reason or "provider disabled",
            )
        if self.health.is_breaker_open():
            return ProviderSignal(
                provider=self.name, ok=False,
                error="circuit breaker open",
            )

        system = build_system_prompt()
        user = build_user_prompt(snapshot.context_text)

        started = time.perf_counter()
        try:
            raw = await self._call_model(system, user)
            latency = (time.perf_counter() - started) * 1000
            signal = parse_provider_response(self.name, raw, latency_ms=latency)
            if signal.ok:
                self.health.record_success(latency)
                self.log.debug("OK: %s @ %.0fms", signal.direction, latency)
            else:
                self.health.record_failure(
                    signal.error or "parse error", latency,
                    breaker_cfg.circuit_breaker_failures,
                    breaker_cfg.circuit_breaker_cooldown_seconds,
                )
                self.log.warning("parse failed: %s", signal.error)
            return signal
        except Exception as exc:  # noqa: BLE001
            latency = (time.perf_counter() - started) * 1000
            err = f"{exc.__class__.__name__}: {exc}"
            self.health.record_failure(
                err, latency,
                breaker_cfg.circuit_breaker_failures,
                breaker_cfg.circuit_breaker_cooldown_seconds,
            )
            self.log.warning("call failed: %s", err)
            return ProviderSignal(
                provider=self.name, ok=False, error=err, latency_ms=latency,
            )
