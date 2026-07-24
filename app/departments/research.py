"""Research Department. Sprint 1: inherits base behavior only —
no business logic yet (see app/departments/base.py and SPRINT1_SUMMARY.md)."""

from __future__ import annotations

from app.departments.base import Department


class ResearchDepartment(Department):
    def __init__(self, logger, send_callback) -> None:
        super().__init__(name="research", logger=logger, send_callback=send_callback)
