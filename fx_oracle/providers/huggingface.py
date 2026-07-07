"""Hugging Face Inference API provider (text-generation)."""
from __future__ import annotations

from fx_oracle.providers.base import AIProvider
from fx_oracle.utils.retry import RetryableHTTPError, async_retry


class HuggingFaceProvider(AIProvider):
    """https://huggingface.co/docs/api-inference"""

    async def _call_model(self, system: str, user: str) -> str:
        model = self.config.model
        url = f"{self.config.base_url.rstrip('/')}/{model}"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        prompt = (
            f"<s>[INST] {system}\n\n{user} [/INST]"
        )
        payload = {
            "inputs": prompt,
            "parameters": {
                "temperature": 0.2, "max_new_tokens": 512,
                "return_full_text": False,
            },
            "options": {"wait_for_model": True},
        }
        async for attempt in async_retry(max_attempts=self.config.max_retries + 1):
            with attempt:
                r = await self.client.post(url, headers=headers, json=payload,
                                            timeout=self.config.timeout_seconds)
                if r.status_code in (408, 425, 429, 500, 502, 503, 504):
                    raise RetryableHTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                data = r.json()
                if isinstance(data, list) and data:
                    item = data[0]
                    if isinstance(item, dict) and "generated_text" in item:
                        return str(item["generated_text"])
                if isinstance(data, dict) and "generated_text" in data:
                    return str(data["generated_text"])
                return ""
        return ""
