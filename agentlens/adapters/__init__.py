"""
AgentLens Adapter Base Class

All framework-specific adapters must inherit from BaseAdapter and implement
the required methods. The adapter is responsible for instrumenting a framework
and emitting TraceEvent objects.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Optional

from agentlens.schema import (
    EventType,
    LLMMetadata,
    ToolMetadata,
    Trace,
    TraceEvent,
)


class BaseAdapter(ABC):
    """Base class for framework-specific adapters."""

    framework_name: str = "unknown"

    def __init__(self, task: str, task_id: str = "", config: dict[str, Any] | None = None):
        self.trace = Trace(
            framework=self.framework_name,
            task=task,
            task_id=task_id,
            config=config or {},
        )
        self._event_stack: list[str] = []  # stack of parent event IDs

    @property
    def current_parent_id(self) -> Optional[str]:
        """Get the current parent event ID from the stack."""
        return self._event_stack[-1] if self._event_stack else None

    def start_event(
        self,
        event_type: EventType,
        name: str,
        llm_metadata: Optional[LLMMetadata] = None,
        tool_metadata: Optional[ToolMetadata] = None,
        extra: dict[str, Any] | None = None,
    ) -> TraceEvent:
        """Start a new trace event. Returns the event so it can be ended later."""
        event = TraceEvent(
            parent_id=self.current_parent_id,
            type=event_type,
            name=name,
            start_time=time.time(),
            end_time=0.0,  # will be set on end
            llm_metadata=llm_metadata,
            tool_metadata=tool_metadata,
            extra=extra or {},
        )
        self._event_stack.append(event.event_id)
        return event

    def end_event(self, event: TraceEvent, **updates: Any) -> TraceEvent:
        """End a trace event, computing duration and adding to trace."""
        event.end_time = time.time()
        event.duration_ms = (event.end_time - event.start_time) * 1000

        # Apply any last-minute updates
        for key, value in updates.items():
            if hasattr(event, key):
                setattr(event, key, value)

        # Pop from stack
        if self._event_stack and self._event_stack[-1] == event.event_id:
            self._event_stack.pop()

        self.trace.events.append(event)
        return event

    def record_event(
        self,
        event_type: EventType,
        name: str,
        start_time: float,
        end_time: float,
        llm_metadata: Optional[LLMMetadata] = None,
        tool_metadata: Optional[ToolMetadata] = None,
        extra: dict[str, Any] | None = None,
    ) -> TraceEvent:
        """Record a complete event (already finished)."""
        event = TraceEvent(
            parent_id=self.current_parent_id,
            type=event_type,
            name=name,
            start_time=start_time,
            end_time=end_time,
            llm_metadata=llm_metadata,
            tool_metadata=tool_metadata,
            extra=extra or {},
        )
        self.trace.events.append(event)
        return event

    def finalize(self, success: Optional[bool] = None, notes: str = "") -> Trace:
        """Finalize the trace, computing summary stats."""
        self.trace.success = success
        self.trace.outcome_notes = notes
        self.trace.compute_summary()
        return self.trace

    @abstractmethod
    def instrument(self) -> None:
        """
        Apply instrumentation to the target framework.
        This should monkey-patch or hook into the framework to capture events.
        """
        ...

    @abstractmethod
    def uninstrument(self) -> None:
        """Remove instrumentation from the target framework."""
        ...
