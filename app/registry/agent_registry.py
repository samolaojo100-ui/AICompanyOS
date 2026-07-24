"""
Agent Registry — Document 06 Addendum A.

Tracks which agents exist, what they can do, and resolves "which agent
should handle this" deterministically:
    1. Capability match
    2. Availability
    3. Lowest current load
    4. Highest priority
    5. Round-robin among remaining ties
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime, timezone


class NoAvailableAgentError(RuntimeError):
    pass


@dataclass
class AgentRecord:
    agent_id: str
    department: str
    capabilities: tuple[str, ...]
    priority: int = 100
    current_load: int = 0
    max_load: int = 1
    status: str = "available"  # "available" | "busy" | "offline"
    registered_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def has_capacity(self) -> bool:
        return self.status == "available" and self.current_load < self.max_load


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentRecord] = {}
        self._round_robin_counters: dict[str, itertools.count] = {}

    def register(self, agent: AgentRecord) -> None:
        self._agents[agent.agent_id] = agent

    def get(self, agent_id: str) -> AgentRecord:
        return self._agents[agent_id]

    def all_agents(self) -> list[AgentRecord]:
        return list(self._agents.values())

    def set_load(self, agent_id: str, current_load: int) -> None:
        self._agents[agent_id].current_load = current_load

    def resolve(self, required_capabilities: list[str]) -> AgentRecord:
        """Deterministically select one agent satisfying all required
        capabilities, per the 5-step algorithm in Document 06 Addendum A."""
        required = set(required_capabilities)

        # Step 1: capability match.
        candidates = [
            a for a in self._agents.values() if required.issubset(set(a.capabilities))
        ]
        if not candidates:
            raise NoAvailableAgentError(
                f"No registered agent has capabilities: {sorted(required)}"
            )

        # Step 2: availability.
        candidates = [a for a in candidates if a.has_capacity()]
        if not candidates:
            raise NoAvailableAgentError(
                f"No available agent (all at capacity or offline) for: {sorted(required)}"
            )

        # Step 3: lowest current load.
        min_load = min(a.current_load for a in candidates)
        candidates = [a for a in candidates if a.current_load == min_load]

        # Step 4: highest priority.
        max_priority = max(a.priority for a in candidates)
        candidates = [a for a in candidates if a.priority == max_priority]

        # Step 5: round-robin among remaining ties.
        if len(candidates) == 1:
            return candidates[0]

        candidates.sort(key=lambda a: a.agent_id)
        key = ",".join(sorted(required))
        counter = self._round_robin_counters.setdefault(key, itertools.count())
        index = next(counter) % len(candidates)
        return candidates[index]
