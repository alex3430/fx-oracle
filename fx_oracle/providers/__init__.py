"""Provider registry: discovery from :mod:`fx_oracle.settings`."""
from __future__ import annotations

import httpx

from fx_oracle.logging_setup import get_logger
from fx_oracle.providers.aimlapi import AIMLAPIProvider
from fx_oracle.providers.base import AIProvider
from fx_oracle.providers.cloudflare import CloudflareProvider
from fx_oracle.providers.gemini import GeminiProvider
from fx_oracle.providers.groq_provider import GroqProvider
from fx_oracle.providers.huggingface import HuggingFaceProvider
from fx_oracle.providers.openrouter import OpenRouterProvider
from fx_oracle.settings import ProviderConfig, get_settings


log = get_logger("providers.registry")


_PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    "openrouter": OpenRouterProvider,
    "gemini": GeminiProvider,
    "groq": GroqProvider,
    "huggingface": HuggingFaceProvider,
    "cloudflare": CloudflareProvider,
    "aimlapi": AIMLAPIProvider,
}


def build_providers(client: httpx.AsyncClient) -> list[AIProvider]:
    """Instantiate every configured & enabled provider."""
    settings = get_settings()
    providers: list[AIProvider] = []
    for name, cfg in settings.providers.items():
        cls = _PROVIDER_CLASSES.get(name)
        if cls is None:
            log.warning("No implementation for provider '%s' -- skipped", name)
            continue
        if not cfg.enabled:
            log.info("Provider '%s' disabled in config", name)
            continue
        providers.append(cls(cfg, client))
    return providers


__all__ = ["AIProvider", "build_providers"]
