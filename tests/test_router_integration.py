import logging
import unittest

from app.ceo.ceo_department import CeoDepartment
from app.ceo.router import CEORouter, RoutingError
from app.departments.research import ResearchDepartment
from app.messaging.envelope import MessageType, Priority, new_envelope


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class TestRouterIntegration(unittest.TestCase):
    def test_message_routes_end_to_end_without_infinite_loop(self):
        router = CEORouter(logger=_silent_logger("test.router"))
        ceo = CeoDepartment(logger=_silent_logger("test.ceo"), send_callback=router.route)
        research = ResearchDepartment(
            logger=_silent_logger("test.research"), send_callback=router.route
        )
        router.register_department(ceo)
        router.register_department(research)

        message = new_envelope(
            sender="ceo.founder_intake",
            recipient="research.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"topic": "test"},
        )

        # Must not raise, must not recurse infinitely.
        router.route(message)

    def test_routing_to_unregistered_department_raises(self):
        router = CEORouter(logger=_silent_logger("test.router2"))
        message = new_envelope(
            sender="ceo.founder_intake",
            recipient="nonexistent.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={},
        )
        with self.assertRaises(RoutingError):
            router.route(message)

    def test_department_rejects_message_addressed_elsewhere(self):
        router = CEORouter(logger=_silent_logger("test.router3"))
        research = ResearchDepartment(
            logger=_silent_logger("test.research2"), send_callback=router.route
        )
        message = new_envelope(
            sender="ceo.founder_intake",
            recipient="qa.default",  # not research
            type=MessageType.TASK_ASSIGNMENT,
            payload={},
        )
        with self.assertRaises(ValueError):
            research.receive_message(message)

    def test_duplicate_registration_raises(self):
        router = CEORouter(logger=_silent_logger("test.router4"))
        research1 = ResearchDepartment(
            logger=_silent_logger("test.research3"), send_callback=router.route
        )
        research2 = ResearchDepartment(
            logger=_silent_logger("test.research4"), send_callback=router.route
        )
        router.register_department(research1)
        with self.assertRaises(RoutingError):
            router.register_department(research2)


if __name__ == "__main__":
    unittest.main()
