"""Architecture Department.

Sprint 1/2: inherits base behavior only — no business logic, purely
simulated completions (see app/departments/base.py).

Sprint 3 (modified — see UPGRADE_GUIDE.md): accepts an optional
llm_gateway and forwards it to the base class along with this
department fixed capability name ("architecture"). The llm_gateway
parameter defaults to None, so `ArchitectureDepartment(logger=..., send_callback=...)`
— every Sprint 1/2 call site and test — continues to work unchanged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.departments.base import Department

if TYPE_CHECKING:
    from app.llm.gateway import LLMGateway


class ArchitectureDepartment(Department):
    def __init__(self, logger, send_callback, llm_gateway: "LLMGateway | None" = None) -> None:
        super().__init__(
            name="architecture",
            logger=logger,
            send_callback=send_callback,
            llm_gateway=llm_gateway,
            llm_capability="architecture",
        )
