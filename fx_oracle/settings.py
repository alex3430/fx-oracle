"""Application settings loader.

Combines environment variables (via python-dotenv) with YAML configuration
files (``config/config.yaml`` + ``config/providers.yaml``) and exposes a
strongly typed, validated singleton :func:`get_settings`.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator


# --------------------------------------------------------------------- paths
ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)


# --------------------------------------------------------------------- models
class EnsembleConfig(BaseModel):
    """Voting thresholds for the ensemble engine."""

    min_successful_providers: int = 2
    min_agreement_ratio: float = 0.6
    min_final_confidence: float = 65.0
    circuit_breaker_failures: int = 3
    circuit_breaker_cooldown_seconds: int = 300


class RiskConfig(BaseModel):
    """Risk / trade-plan parameters."""

    atr_entry_zone_fraction: float = 0.25
    atr_stop_multiplier: float = 1.0
    min_risk_reward: float = 1.5
    structure_lookback: int = 60


class NetworkConfig(BaseModel):
    """HTTP client tuning."""

    http_timeout_seconds: float = 30.0
    http_connect_timeout_seconds: float = 10.0
    max_keepalive_connections: int = 10


class UIConfig(BaseModel):
    """UI-related toggles."""

    refresh_rate_hz: int = 4
    show_disclaimer_footer: bool = True


class ProviderConfig(BaseModel):
    """Single AI-provider entry (from ``providers.yaml``)."""

    name: str
    enabled: bool = True
    weight: float = 1.0
    model: str
    base_url: str = ""
    api_key_env: str
    account_id_env: str | None = None
    timeout_seconds: float = 30.0
    max_retries: int = 2

    @field_validator("weight")
    @classmethod
    def _weight_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError("provider weight must be >= 0")
        return v

    def get_api_key(self) -> str | None:
        return os.getenv(self.api_key_env) or None

    def get_account_id(self) -> str | None:
        if not self.account_id_env:
            return None
        return os.getenv(self.account_id_env) or None


class AppConfig(BaseModel):
    """Root configuration object."""

    name: str = "FX-Oracle"
    version: str = "1.0.0"

    default_pairs: list[str] = Field(default_factory=lambda: ["EURUSD"])
    default_timeframes: list[str] = Field(
        default_factory=lambda: ["M5", "M15", "H1", "H4", "D1"]
    )
    candles_per_timeframe: int = 200
    feed_order: list[str] = Field(
        default_factory=lambda: ["twelvedata", "exchangerate", "alphavantage"]
    )
    cache_ttl: dict[str, int] = Field(
        default_factory=lambda: {"M5": 60, "M15": 120, "H1": 300, "H4": 600, "D1": 3600}
    )

    ensemble: EnsembleConfig = Field(default_factory=EnsembleConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    ui: UIConfig = Field(default_factory=UIConfig)

    providers: dict[str, ProviderConfig] = Field(default_factory=dict)


# --------------------------------------------------------------------- loader
def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _load_settings() -> AppConfig:
    """Perform the load exactly once."""
    # dotenv is idempotent; safe to call multiple times.
    load_dotenv(ROOT_DIR / ".env", override=False)

    main_cfg = _read_yaml(CONFIG_DIR / "config.yaml")
    providers_cfg = _read_yaml(CONFIG_DIR / "providers.yaml")

    app_section = main_cfg.pop("app", {}) or {}

    data: dict[str, Any] = {
        "name": app_section.get("name", "FX-Oracle"),
        "version": app_section.get("version", "1.0.0"),
    }
    data.update(main_cfg)

    prov_raw: dict[str, Any] = (providers_cfg.get("providers") or {})
    provider_models: dict[str, ProviderConfig] = {}
    for pname, pcfg in prov_raw.items():
        if not isinstance(pcfg, dict):
            continue
        provider_models[pname] = ProviderConfig(name=pname, **pcfg)
    data["providers"] = provider_models

    return AppConfig(**data)


@lru_cache(maxsize=1)
def get_settings() -> AppConfig:
    """Return the memoised, validated application settings object."""
    return _load_settings()


def reload_settings() -> AppConfig:
    """Force a settings reload (useful in tests)."""
    get_settings.cache_clear()
    return get_settings()
