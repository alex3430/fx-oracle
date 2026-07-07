"""OpenRouter provider (OpenAI-compatible chat completions)."""
from __future__ import annotations

from fx_oracle.providers.base import AIProvider
from fx_oracle.utils.retry import RetryableHTTPError, async_retry


class OpenRouterProvider(AIProvider):
    """https://openrouter.ai/docs -- OpenAI-compatible API."""

    async def _call_model(self, system: str, user: str) -> str:
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/fx-oracle",
            "X-Title": "FX-Oracle",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        async for attempt in async_retry(max_attempts=self.config.max_retries + 1):
            with attempt:
                r = await self.client.post(url, headers=headers, json=payload,
                                            timeout=self.config.timeout_seconds)
                if r.status_code in (408, 425, 429, 500, 502, 503, 504):
                    raise RetryableHTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                data = r.json()
                return data["choices"][0]["message"]["content"] or ""
        return ""
