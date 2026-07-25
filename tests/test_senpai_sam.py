import pytest

from app.registry.agent_registry import AgentRegistry
from app.agents.senpai_sam import register, AGENT_ID


def test_register_senpai_sam():
    registry = AgentRegistry()
    rec = register(registry, department="research", priority=50, max_load=2)
    assert rec.agent_id == AGENT_ID
    assert registry.get(AGENT_ID) is rec
    assert rec.department == "research"
    assert rec.capabilities == ("research",)
    assert rec.priority == 50
    assert rec.max_load == 2
