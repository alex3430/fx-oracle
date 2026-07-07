"""Google Gemini (AI Studio) provider."""
from __future__ import annotations

from fx_oracle.providers.base import AIProvider
from fx_oracle.utils.retry import RetryableHTTPError, async_retry


class GeminiProvider(AIProvider):
    """https://ai.google.dev/api/rest -- generateContent endpoint."""

    async def _call_model(self, system: str, user: str) -> str:
        model = self.config.model
        url = f"{self.config.base_url.rstrip('/')}/models/{model}:generateContent"
        params = {"key": self._api_key}
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {"role": "user", "parts": [{"text": user}]},
            ],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        async for attempt in async_retry(max_attempts=self.config.max_retries + 1):
            with attempt:
                r = await self.client.post(url, params=params, json=payload,
                                           timeout=self.config.timeout_seconds)
                if r.status_code in (408, 425, 429, 500, 502, 503, 504):
                    raise RetryableHTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                data = r.json()
                cands = data.get("candidates") or []
                if not cands:
                    return ""
                parts = cands[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in parts)
        return ""
