"""
Offline Provider.

Deterministic, zero-network, zero-dependency provider. This is the
default provider for the whole system — nothing in AI Company OS
requires an API key or network access to run. It's also the Gateway's
fallback target when a real provider fails, which is what keeps
`python main.py` working even with no network (this sandbox has none)
or an unconfigured/invalid API key.

Output is clearly labeled as not being a real LLM response — this
should never be mistaken for actual generated content.
"""

from __future__ import annotations

import time

from app.llm.provider import LLMProvider, LLMResponse

OFFLINE_MODEL_NAME = "offline-stub-v1"


class OfflineProvider(LLMProvider):
    name = "offline"

    def generate(self, *, capability: str, system: str, prompt: str) -> LLMResponse:
        start = time.monotonic()
        preview = prompt.strip().replace("\n", " ")[:120]
        text = (
            f"[OFFLINE PROVIDER — no real LLM call made] "
            f"Simulated '{capability}' output for prompt: \"{preview}\""
        )
        latency_ms = int((time.monotonic() - start) * 1000)
        return LLMResponse(
            text=text,
            provider=self.name,
            model=OFFLINE_MODEL_NAME,
            prompt_chars=len(prompt),
            completion_chars=len(text),
            latency_ms=latency_ms,
        )
