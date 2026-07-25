"""
LLM Provider interface.

Every provider (offline stub, Anthropic, and any future one) implements
this one method. Departments and the Gateway never depend on a specific
provider's SDK or request/response shape — only on this interface. This
is what makes "swap Claude for another model" (your original goal for
the whole LLM Gateway concept) a config change, not a code change.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMProviderError(RuntimeError):
    """Raised by a provider when generation fails (network error, bad
    API key, non-2xx response, timeout, malformed response, etc.).
    The Gateway catches this specifically to decide whether to fall
    back to another provider."""


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_chars: int
    completion_chars: int
    latency_ms: int


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def generate(self, *, capability: str, system: str, prompt: str) -> LLMResponse:
        """Generate a response. Must raise LLMProviderError (not let a
        provider-specific exception escape) on any failure, so the
        Gateway's fallback logic works uniformly across providers."""
        raise NotImplementedError
