"""
LLM Gateway.

Departments ask for a capability ("research", "coding", ...), never a
specific provider or model. The Gateway resolves capability -> provider
via config, calls it, records usage, and — critically — falls back to
the offline provider on any failure rather than letting the whole
pipeline crash. This is what keeps `python main.py` working in any
environment (no network, no API key, expired key, rate limited) while
still doing real work when a provider is configured and reachable.
"""

from __future__ import annotations

from logging import Logger

from app.llm.provider import LLMProvider, LLMProviderError, LLMResponse
from app.llm.usage_ledger import LLMUsageLedger

DEFAULT_SYSTEM_PROMPT_TEMPLATE = (
    "You are the {department} department of an AI company. "
    "Perform the requested {capability} work concisely and factually."
)


class LLMGateway:
    def __init__(
        self,
        *,
        providers: dict[str, LLMProvider],
        capability_map: dict[str, str],
        fallback_provider_name: str,
        usage_ledger: LLMUsageLedger,
        logger: Logger,
    ) -> None:
        if fallback_provider_name not in providers:
            raise ValueError(
                f"fallback_provider_name '{fallback_provider_name}' is not in providers: "
                f"{list(providers)}"
            )
        self._providers = providers
        self._capability_map = capability_map
        self._fallback_provider_name = fallback_provider_name
        self._usage_ledger = usage_ledger
        self._logger = logger

    def _provider_for(self, capability: str) -> LLMProvider:
        provider_name = self._capability_map.get(capability, self._fallback_provider_name)
        provider = self._providers.get(provider_name)
        if provider is None:
            self._logger.warning(
                "Capability '%s' maps to unregistered provider '%s'; using fallback '%s'.",
                capability,
                provider_name,
                self._fallback_provider_name,
            )
            return self._providers[self._fallback_provider_name]
        return provider

    def generate(
        self,
        *,
        capability: str,
        department: str,
        prompt: str,
        system: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
    ) -> LLMResponse:
        resolved_system = system or DEFAULT_SYSTEM_PROMPT_TEMPLATE.format(
            department=department, capability=capability
        )
        provider = self._provider_for(capability)

        try:
            response = provider.generate(capability=capability, system=resolved_system, prompt=prompt)
            self._usage_ledger.record(
                task_id=task_id,
                correlation_id=correlation_id,
                department=department,
                capability=capability,
                provider=response.provider,
                model=response.model,
                success=True,
                prompt_chars=response.prompt_chars,
                completion_chars=response.completion_chars,
                latency_ms=response.latency_ms,
            )
            return response
        except LLMProviderError as exc:
            self._logger.warning(
                "Provider '%s' failed for department=%s capability=%s: %s — falling back to '%s'.",
                provider.name,
                department,
                capability,
                exc,
                self._fallback_provider_name,
            )
            self._usage_ledger.record(
                task_id=task_id,
                correlation_id=correlation_id,
                department=department,
                capability=capability,
                provider=provider.name,
                model=None,
                success=False,
                error=str(exc),
            )

            if provider.name == self._fallback_provider_name:
                # The fallback provider itself failed — nothing left to
                # fall back to. This should be effectively impossible for
                # OfflineProvider (no I/O, can't fail), but don't mask it
                # if it somehow does.
                raise

            fallback = self._providers[self._fallback_provider_name]
            fallback_response = fallback.generate(
                capability=capability, system=resolved_system, prompt=prompt
            )
            self._usage_ledger.record(
                task_id=task_id,
                correlation_id=correlation_id,
                department=department,
                capability=capability,
                provider=fallback_response.provider,
                model=fallback_response.model,
                success=True,
                prompt_chars=fallback_response.prompt_chars,
                completion_chars=fallback_response.completion_chars,
                latency_ms=fallback_response.latency_ms,
            )
            return fallback_response
