"""
ContextBuilder.

Assembles one complete context object before every LLM call, instead of
departments handing the Gateway a bare prompt string. This is what
"load memory before reasoning" (Sprint 4 Department Integration
requirement) actually means in code: retrieval happens here, once, in
one place, rather than being duplicated per department.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.memory.retrieval import MemoryRetrieverInterface

DEFAULT_SYSTEM_TEMPLATE = (
    "You are the {department} department of an AI company. "
    "Use the provided context — prior decisions and relevant memories — "
    "to inform your work. Be concise and factual."
)


@dataclass(frozen=True)
class LLMContext:
    system_prompt: str
    current_task: str
    previous_decisions: tuple[str, ...]
    relevant_memories: tuple[str, ...]
    recent_conversation: tuple[str, ...]
    department_instructions: str

    def to_system(self) -> str:
        """Render the system-level portion (identity + department-specific
        instructions) as a single string for LLMProvider.generate(system=...)."""
        parts = [self.system_prompt]
        if self.department_instructions:
            parts.append(f"Department-specific instructions: {self.department_instructions}")
        return "\n".join(parts)

    def to_prompt(self) -> str:
        """Render the task-specific portion (everything that changes per
        call) as a single string for LLMProvider.generate(prompt=...)."""
        sections = [f"Current task:\n{self.current_task}"]
        if self.previous_decisions:
            decisions_text = "\n".join(f"- {d}" for d in self.previous_decisions)
            sections.append(f"Previous decisions on this task:\n{decisions_text}")
        if self.relevant_memories:
            memories_text = "\n".join(f"- {m}" for m in self.relevant_memories)
            sections.append(f"Relevant memories from past work:\n{memories_text}")
        if self.recent_conversation:
            conversation_text = "\n".join(self.recent_conversation)
            sections.append(f"Recent conversation:\n{conversation_text}")
        return "\n\n".join(sections)


class ContextBuilder:
    def __init__(
        self,
        retriever: MemoryRetrieverInterface,
        department_instructions: dict[str, str] | None = None,
    ) -> None:
        self._retriever = retriever
        self._instructions = department_instructions or {}

    def build(
        self,
        *,
        task_id: str,
        department: str,
        current_task_text: str,
        recent_conversation: list[str] | None = None,
    ) -> LLMContext:
        task_context = self._retriever.retrieve_for_task(task_id)
        related = self._retriever.retrieve_related(current_task_text, limit=5)

        return LLMContext(
            system_prompt=DEFAULT_SYSTEM_TEMPLATE.format(department=department),
            current_task=current_task_text,
            previous_decisions=tuple(d.decision for d in task_context.decisions),
            relevant_memories=tuple(m.summary for m in related),
            recent_conversation=tuple(recent_conversation or []),
            department_instructions=self._instructions.get(department, ""),
        )
