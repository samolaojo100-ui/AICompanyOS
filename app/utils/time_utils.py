"""Shared timestamp helper — single source of truth for the envelope's
ISO 8601 UTC timestamp format used across the codebase."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
