"""Senpai Sam agent scaffold.

Provides a small registration helper so the agent can be registered
with the project's `AgentRegistry` during startup or tests.
"""
from __future__ import annotations

from typing import Tuple

from app.registry.agent_registry import AgentRecord, AgentRegistry


AGENT_ID = "senpai_sam"
DEFAULT_DEPARTMENT = "research"


def register(
    registry: AgentRegistry,
    department: str = DEFAULT_DEPARTMENT,
    capabilities: Tuple[str, ...] | None = None,
    priority: int = 100,
    max_load: int = 1,
) -> AgentRecord:
    """Register `senpai_sam` with the given `registry`.

    Returns the created `AgentRecord`.
    """
    caps = capabilities if capabilities is not None else (department,)
    record = AgentRecord(
        agent_id=AGENT_ID,
        department=department,
        capabilities=tuple(caps),
        priority=priority,
        max_load=max_load,
    )
    registry.register(record)
    return record
