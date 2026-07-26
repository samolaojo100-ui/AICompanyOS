"""Architecture Department.

Sprint 1/2: inherits base behavior only — no business logic, purely
simulated completions (see app/departments/base.py).

Sprint 3: accepts an optional llm_gateway, forwarded to the base class
along with this department fixed capability name ("architecture").

Sprint 4: accepts three more optional params — context_builder,
memory_store, summarizer — all forwarded to the base class unchanged.
Every parameter defaults to None, so `ArchitectureDepartment(logger=..., send_callback=...)`
— every Sprint 1/2/3 call site and test — continues to work unchanged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.departments.base import Department

if TYPE_CHECKING:
    from app.llm.gateway import LLMGateway
    from app.memory.context_builder import ContextBuilder
    from app.memory.memory_store import MemoryStore
    from app.memory.summarizer import MemorySummarizer


class ArchitectureDepartment(Department):
    def __init__(
        self,
        logger,
        send_callback,
        llm_gateway: "LLMGateway | None" = None,
        context_builder: "ContextBuilder | None" = None,
        memory_store: "MemoryStore | None" = None,
        summarizer: "MemorySummarizer | None" = None,
    ) -> None:
        super().__init__(
            name="architecture",
            logger=logger,
            send_callback=send_callback,
            llm_gateway=llm_gateway,
            llm_capability="architecture",
            context_builder=context_builder,
            memory_store=memory_store,
            summarizer=summarizer,
        )
