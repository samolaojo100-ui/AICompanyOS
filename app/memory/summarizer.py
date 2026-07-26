"""
MemorySummarizer.

If an LLM Gateway is available, summarization is just another Gateway
capability ("summarization") — it inherits the Gateway's existing
offline-fallback behavior for free (see app/llm/gateway.py), so this
class doesn't need to duplicate that logic. If no Gateway was even
provided at construction time (llm_gateway=None), summarization falls
back to a fully deterministic, dependency-free truncation — the same
"never crash the pipeline over this" philosophy used throughout
Sprint 3's LLM integration.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.llm.gateway import LLMGateway

DEFAULT_MAX_CHARS = 240


class MemorySummarizer:
    def __init__(self, llm_gateway: "LLMGateway | None" = None) -> None:
        self._gateway = llm_gateway

    def summarize_task(
        self, *, task_id: str, department: str, output_text: str, max_chars: int = DEFAULT_MAX_CHARS
    ) -> str:
        """Summarize one department's completed output for storage as a
        memory. Tries the Gateway first (capability="summarization");
        falls back to deterministic truncation on any failure — this is
        a last-resort guard beyond the Gateway's own offline fallback,
        matching the pattern already used in
        Department._build_completion_payload."""
        if self._gateway is not None:
            try:
                response = self._gateway.generate(
                    capability="summarization",
                    department=department,
                    prompt=f"Summarize the following {department} output in one or two sentences:\n\n{output_text}",
                    task_id=task_id,
                )
                return response.text
            except Exception:  # noqa: BLE001 — last-resort guard, see docstring
                pass
        return self._deterministic_summary(output_text, max_chars=max_chars)

    def summarize_conversation(self, messages: list[str], *, max_chars: int = DEFAULT_MAX_CHARS) -> str:
        """Summarize a sequence of conversation turns (plain strings —
        callers extract whatever text representation they want from
        MessageEnvelope payloads before calling this)."""
        joined = " ".join(m.strip() for m in messages if m.strip())
        if self._gateway is not None:
            try:
                response = self._gateway.generate(
                    capability="summarization",
                    department="ceo",
                    prompt=f"Summarize this conversation in one or two sentences:\n\n{joined}",
                )
                return response.text
            except Exception:  # noqa: BLE001
                pass
        return self._deterministic_summary(joined, max_chars=max_chars)

    def summarize_output(self, text: str, *, max_chars: int = DEFAULT_MAX_CHARS) -> str:
        """Condense a long output before storing it — deterministic only
        (no LLM call), since this is meant as a cheap, always-available
        guard against storing enormous blobs, not a quality summary."""
        return self._deterministic_summary(text, max_chars=max_chars)

    @staticmethod
    def _deterministic_summary(text: str, *, max_chars: int) -> str:
        cleaned = " ".join(text.split())
        if len(cleaned) <= max_chars:
            return cleaned
        truncated = cleaned[:max_chars].rsplit(" ", 1)[0]
        return f"{truncated}..."
