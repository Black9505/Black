"""Streaming AI team orchestrator for live session logging.

Emits each step's progress (role, status, partial content) to a callback
so the UI can display real-time updates during AI team execution.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from app.agents.team import AITeamOrchestrator

logger = logging.getLogger(__name__)

__all__ = [
    "StreamingTeamOrchestrator",
    "StepEvent",
]


class StepEvent:
    """Represents a single step in the AI team execution pipeline."""

    def __init__(
        self,
        role: str,
        status: str,
        content: str = "",
        timestamp: Optional[str] = None,
    ) -> None:
        self.role = role
        self.status = status
        self.content = content
        self.timestamp = timestamp or ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "status": self.status,
            "content": self.content,
            "timestamp": self.timestamp,
        }


class StreamingTeamOrchestrator:
    """AI team orchestrator with real-time streaming output.

    Extends ``AITeamOrchestrator`` to emit each step's progress
    via a ``on_step`` callback that receives ``StepEvent`` instances.
    """

    def __init__(
        self,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        on_step: Optional[Callable[[StepEvent], None]] = None,
    ) -> None:
        self._orchestrator = AITeamOrchestrator(model=model, timeout=timeout)
        self._on_step = on_step
        self._events: list[StepEvent] = []

    def _emit(self, role: str, status: str, content: str = "") -> None:
        """Emit a step event through the callback."""
        event = StepEvent(role=role, status=status, content=content)
        self._events.append(event)
        if self._on_step is not None:
            try:
                self._on_step(event)
            except Exception as exc:
                logger.warning("Step callback failed: %s", exc)

    def run_task(
        self,
        task: str,
        on_step: Optional[Callable[[str, str], None]] = None,
    ) -> dict[str, Any]:
        """Run the AI team with streaming output.

        Parameters
        ----------
        task : str
            The user's task description.
        on_step : callable, optional
            Legacy callback ``(role, status)`` for backward compatibility.

        Returns
        -------
        dict
            Results from all team members.
        """
        # Clear previous events to prevent memory leak across multiple run_task calls
        self._events.clear()

        # Wrap legacy callback
        if on_step is not None:
            original_on_step = self._on_step

            def combined_callback(role: str, status: str) -> None:
                original_on_step(StepEvent(role=role, status=status))
                on_step(role, status)

            self._on_step = combined_callback

        results = {}

        # ARCHITECT
        self._emit("ARCHITECT", "Работает")
        results["ARCHITECT"] = self._orchestrator.ask(
            "ARCHITECT",
            "Проанализируй задачу и подготовь технический план:\n\n" + task,
        )
        self._emit("ARCHITECT", "Завершено", results["ARCHITECT"])

        # CODER
        self._emit("CODER", "Работает")
        coder_prompt = (
            "Исходная задача:\n" + task
            + "\n\nПлан ARCHITECT:\n" + results["ARCHITECT"]
            + "\n\nРеализуй решение. Приводи полный код."
        )
        results["CODER"] = self._orchestrator.ask("CODER", coder_prompt)
        self._emit("CODER", "Завершено", results["CODER"])

        # REVIEWER
        self._emit("REVIEWER", "Работает")
        reviewer_prompt = (
            "Задача:\n" + task
            + "\n\nКод CODER:\n" + results["CODER"]
            + "\n\nПроведи техническую проверку."
        )
        results["REVIEWER"] = self._orchestrator.ask("REVIEWER", reviewer_prompt)
        self._emit("REVIEWER", "Завершено", results["REVIEWER"])

        # DEBUGGER
        self._emit("DEBUGGER", "Работает")
        debugger_prompt = (
            "Исходная задача:\n" + task
            + "\n\nКод CODER:\n" + results["CODER"]
            + "\n\nЗамечания REVIEWER:\n" + results["REVIEWER"]
            + "\n\nПодготовь исправленный итоговый вариант."
        )
        results["DEBUGGER"] = self._orchestrator.ask("DEBUGGER", debugger_prompt)
        self._emit("DEBUGGER", "Завершено", results["DEBUGGER"])

        return results

    @property
    def events(self) -> list[StepEvent]:
        """All emitted step events."""
        return list(self._events)

    @property
    def event_count(self) -> int:
        """Number of emitted events."""
        return len(self._events)
