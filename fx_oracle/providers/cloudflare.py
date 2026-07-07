"""Cloudflare Workers AI provider."""
from __future__ import annotations

from fx_oracle.providers.base import AIProvider
from fx_oracle.utils.retry import RetryableHTTPError, async_retry


class CloudflareProvider(AIProvider):
    """https://developers.cloudflare.com/workers-ai/"""

    async def _call_model(self, system: str, user: str) -> str:
        account_id = self.config.get_account_id()
        if not account_id:
            raise RuntimeError(
                f"missing account id env var {self.config.account_id_env}"
            )
        model = self.config.model
        url = (f"{self.config.base_url.rstrip('/')}/{account_id}"
               f"/ai/run/{model}")
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        async for attempt in async_retry(max_attempts=self.config.max_retries + 1):
            with attempt:
                r = await self.client.post(url, headers=headers, json=payload,
                                            timeout=self.config.timeout_seconds)
                if r.status_code in (408, 425, 429, 500, 502, 503, 504):
                    raise RetryableHTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                data = r.json()
                result = data.get("result") or {}
                if isinstance(result, dict):
                    return str(result.get("response") or result.get("output") or "")
                return ""
        return ""
