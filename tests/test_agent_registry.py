import unittest

from app.registry.agent_registry import AgentRecord, AgentRegistry, NoAvailableAgentError


class TestAgentRegistry(unittest.TestCase):
    def test_resolve_no_matching_capability_raises(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(agent_id="a1", department="backend", capabilities=("python",))
        )
        with self.assertRaises(NoAvailableAgentError):
            registry.resolve(["rust"])

    def test_resolve_excludes_unavailable_agents(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(
                agent_id="a1",
                department="backend",
                capabilities=("python",),
                status="offline",
            )
        )
        with self.assertRaises(NoAvailableAgentError):
            registry.resolve(["python"])

    def test_resolve_prefers_lowest_load(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(
                agent_id="busy",
                department="backend",
                capabilities=("python",),
                current_load=5,
                max_load=8,
            )
        )
        registry.register(
            AgentRecord(
                agent_id="idle",
                department="backend",
                capabilities=("python",),
                current_load=1,
                max_load=8,
            )
        )
        chosen = registry.resolve(["python"])
        self.assertEqual(chosen.agent_id, "idle")

    def test_resolve_prefers_higher_priority_after_load_tie(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(
                agent_id="low_priority",
                department="backend",
                capabilities=("python",),
                current_load=0,
                priority=50,
            )
        )
        registry.register(
            AgentRecord(
                agent_id="high_priority",
                department="backend",
                capabilities=("python",),
                current_load=0,
                priority=200,
            )
        )
        chosen = registry.resolve(["python"])
        self.assertEqual(chosen.agent_id, "high_priority")

    def test_resolve_round_robins_among_full_ties(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(agent_id="x1", department="backend", capabilities=("python",))
        )
        registry.register(
            AgentRecord(agent_id="x2", department="backend", capabilities=("python",))
        )
        first = registry.resolve(["python"])
        second = registry.resolve(["python"])
        third = registry.resolve(["python"])
        self.assertNotEqual(first.agent_id, second.agent_id)
        self.assertEqual(first.agent_id, third.agent_id)

    def test_capability_subset_matching(self):
        registry = AgentRegistry()
        registry.register(
            AgentRecord(
                agent_id="full_stack",
                department="backend",
                capabilities=("python", "fastapi", "postgresql"),
            )
        )
        chosen = registry.resolve(["python", "fastapi"])
        self.assertEqual(chosen.agent_id, "full_stack")


if __name__ == "__main__":
    unittest.main()
