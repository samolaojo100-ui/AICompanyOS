"""
Anthropic Provider.

Real HTTP calls to the Anthropic Messages API, using only the standard
library (`urllib.request`) — no `anthropic` SDK dependency, consistent
with the Dependency Policy established in Sprint 1 (see DEPENDENCIES.md).

IMPORTANT — untested in this sandbox: this environment has no network
access (see the container's network configuration), so this class has
been compile-checked and structurally reviewed, but a real API call has
never actually succeeded against it here. Before relying on this in
production, verify:
    1. The model string in config.yaml still matches a current model.
    2. A real ANTHROPIC_API_KEY works end-to-end from an environment
       that actually has network access.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from app.llm.provider import LLMProvider, LLMProviderError, LLMResponse

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout_seconds: int = 30, max_tokens: int = 1024) -> None:
        if not api_key:
            raise ValueError("AnthropicProvider requires a non-empty api_key.")
        self._api_key = api_key
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._max_tokens = max_tokens

    def generate(self, *, capability: str, system: str, prompt: str) -> LLMResponse:
        payload = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        request = urllib.request.Request(
            ANTHROPIC_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": ANTHROPIC_API_VERSION,
                "content-type": "application/json",
            },
            method="POST",
        )

        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            raise LLMProviderError(
                f"Anthropic API returned HTTP {exc.code} for capability '{capability}': {body[:500]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMProviderError(
                f"Anthropic API request failed for capability '{capability}': {exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise LLMProviderError(
                f"Anthropic API request timed out after {self._timeout_seconds}s "
                f"for capability '{capability}'."
            ) from exc

        latency_ms = int((time.monotonic() - start) * 1000)

        try:
            data = json.loads(raw_body)
            text = data["content"][0]["text"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                f"Anthropic API returned an unparsable response body: {raw_body[:500]}"
            ) from exc

        return LLMResponse(
            text=text,
            provider=self.name,
            model=self._model,
            prompt_chars=len(prompt),
            completion_chars=len(text),
            latency_ms=latency_ms,
        )
