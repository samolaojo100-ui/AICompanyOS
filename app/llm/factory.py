"""
Gateway factory.

Builds an LLMGateway from Config. Deliberately conservative: if anything
about the "real" provider configuration is missing or invalid (no API
key, unknown provider name), this logs a warning and falls back to an
offline-only Gateway rather than raising — so `python main.py` never
fails to start due to LLM misconfiguration. Whether a given *call*
succeeds or falls back at runtime is a separate, per-call concern handled
by LLMGateway.generate() itself.
"""

from __future__ import annotations

from logging import Logger

from app.config.loader import Config
from app.llm.gateway import LLMGateway
from app.llm.provider import LLMProvider
from app.llm.providers.anthropic_provider import AnthropicProvider
from app.llm.providers.offline_provider import OfflineProvider
from app.llm.usage_ledger import LLMUsageLedger

# Every department's default capability. Kept here (not per-department)
# so the full capability -> provider mapping is visible in one place.
DEFAULT_CAPABILITY_MAP_KEY = "llm.capability_map"

_DEFAULT_CAPABILITIES = ("research", "architecture", "coding", "review", "summarization")


def build_gateway(config: Config, usage_ledger: LLMUsageLedger, logger: Logger) -> LLMGateway:
    providers: dict[str, LLMProvider] = {"offline": OfflineProvider()}

    default_provider = str(config.get("llm.default_provider", "offline"))
    api_key = config.get("ANTHROPIC_API_KEY")

    if default_provider == "anthropic":
        if not api_key:
            logger.warning(
                "llm.default_provider is 'anthropic' but ANTHROPIC_API_KEY is not set "
                "(check .env). Falling back to 'offline' for all capabilities."
            )
            default_provider = "offline"
        else:
            model = str(config.get("llm.anthropic.model", "claude-sonnet-5"))
            timeout_seconds = int(config.get("llm.anthropic.timeout_seconds", 30))
            providers["anthropic"] = AnthropicProvider(
                api_key=str(api_key), model=model, timeout_seconds=timeout_seconds
            )

    # Every capability maps to the resolved default provider unless a
    # capability-specific override exists in config (llm.capabilities.<name>).
    capability_map: dict[str, str] = {}
    for capability in _DEFAULT_CAPABILITIES:
        override = config.get(f"llm.capabilities.{capability}")
        capability_map[capability] = str(override) if override else default_provider

    logger.info(
        "LLM Gateway configured. Providers available: %s. Capability map: %s",
        list(providers.keys()),
        capability_map,
    )

    return LLMGateway(
        providers=providers,
        capability_map=capability_map,
        fallback_provider_name="offline",
        usage_ledger=usage_ledger,
        logger=logger,
    )
