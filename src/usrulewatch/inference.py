"""DigitalOcean serverless inference client.

OpenAI-compatible chat completions at ``https://inference.do-ai.run``.
Authenticates with a model access key (created in the DO control panel).
Never logs or persists the key or the response content beyond the
summaries cache.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

BASE_URL = "https://inference.do-ai.run"
AUTH_SCHEME = "Bearer"

# Point-in-time pricing from the DO inference pricing page (2026-12),
# USD per token. Used for budget reserve/reconcile, not for billing truth.
MODELS = {
    "glm-5.3-flash": {"input": 0.15 / 1e6, "output": 0.50 / 1e6},
    "openai-gpt-oss-120b": {"input": 0.10 / 1e6, "output": 0.70 / 1e6},
    "deepseek-v4.1-flash-1214": {"input": 0.30 / 1e6, "output": 1.20 / 1e6},
}

BAKEOFF_MODELS = list(MODELS)


@dataclass(frozen=True)
class Completion:
    content: str
    input_tokens: int
    output_tokens: int
    model: str

    @property
    def cost_usd(self) -> float:
        price = MODELS.get(self.model, {"input": 0.0, "output": 0.0})
        return self.input_tokens * price["input"] + self.output_tokens * price["output"]


def worst_case_cost(model: str, input_tokens: int, max_output_tokens: int) -> float:
    price = MODELS[model]
    return input_tokens * price["input"] + max_output_tokens * price["output"]


class InferenceError(RuntimeError):
    pass


class InferenceClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = BASE_URL,
        timeout: float = 120.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ):
        header_value = AUTH_SCHEME + " " + api_key
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": header_value},
            timeout=timeout,
            transport=transport,
        )
        self.max_retries = max_retries

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def complete(
        self,
        model: str,
        messages: list[dict],
        max_completion_tokens: int = 3000,
        temperature: float = 0.2,
        extra: dict | None = None,
    ) -> Completion:
        """One chat completion with retry on transient errors."""
        body = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": max_completion_tokens,
            "temperature": temperature,
        }
        if extra:
            body.update(extra)

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = self._client.post("/v1/chat/completions", json=body)
                if resp.status_code in (429, 500, 502, 503, 504):
                    retry_after = resp.headers.get("retry-after")
                    delay = float(retry_after) if retry_after else 2.0 * (attempt + 1)
                    time.sleep(min(delay, 30.0))
                    continue
                if resp.status_code != 200:
                    raise InferenceError(
                        f"inference HTTP {resp.status_code}: {resp.text[:300]}"
                    )
                data = resp.json()
                choice = data["choices"][0]
                usage = data.get("usage") or {}
                return Completion(
                    choice["message"]["content"] or "",
                    int(usage.get("prompt_tokens", 0)),
                    int(usage.get("completion_tokens", 0)),
                    model,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                time.sleep(2.0 * (attempt + 1))
        raise InferenceError(f"inference failed after retries: {last_error or 'server errors'}")
