"""
CEO Department endpoint.

The CEO Router (app/ceo/router.py) forwards messages; it does not itself
receive them. The CEO is also one of the five Sprint 1 departments and
needs its own addressable inbox — e.g. so that status updates and
completions sent back to "ceo.founder_intake" have somewhere to land.
This is intentionally the same minimal Sprint 1 behavior as every other
department (see app/departments/base.py): validate, log, acknowledge.
"""

from __future__ import annotations

from app.departments.base import Department


class CeoDepartment(Department):
    def __init__(self, logger, send_callback) -> None:
        super().__init__(name="ceo", logger=logger, send_callback=send_callback)
