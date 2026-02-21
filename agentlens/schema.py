"""
AgentLens Trace Event Schema

Core data models for trace events captured from coding agent frameworks.
All adapters must emit events conforming to these models.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class EventType(str, Enum):
    """Type of event in an agent execution trace."""

    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    PLANNING = "planning"
    RETRY = "retry"
    ERROR = "error"
    USER_INPUT = "user_input"
    COORDINATION = "coordination"  # overhead: routing, parsing, formatting


class LLMMetadata(BaseModel):
    """Metadata specific to an LLM API call."""

    model: str = ""
    provider: str = ""  # openai, anthropic, local, etc.
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    temperature: Optional[float] = None
    streaming: bool = False
    cached: bool = False  # whether prompt caching was used
    cost_usd: Optional[float] = None  # estimated cost


class ToolMetadata(BaseModel):
    """Metadata specific to a tool/command execution."""

    tool_name: str = ""
    command: str = ""
    exit_code: Optional[int] = None
    output_preview: str = ""  # first ~200 chars of output
    output_bytes: int = 0


class TraceEvent(BaseModel):
    """A single event in an agent execution trace."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    parent_id: Optional[str] = None  # parent event ID for DAG construction
    type: EventType
    name: str  # human-readable name, e.g. "GPT-4o completion", "bash: grep"
    start_time: float  # unix timestamp
    end_time: float  # unix timestamp
    duration_ms: float = 0.0  # computed field

    # Optional typed metadata
    llm_metadata: Optional[LLMMetadata] = None
    tool_metadata: Optional[ToolMetadata] = None

    # Retry tracking
    retry_of: Optional[str] = None  # event_id of the original event being retried
    retry_count: int = 0

    # Free-form metadata for adapter-specific data
    extra: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        """Compute duration after init."""
        if self.duration_ms == 0.0 and self.end_time > self.start_time:
            self.duration_ms = (self.end_time - self.start_time) * 1000


class TraceSummary(BaseModel):
    """Summary statistics for a complete trace."""

    total_duration_ms: float = 0.0
    total_events: int = 0
    llm_call_count: int = 0
    tool_call_count: int = 0
    retry_count: int = 0
    error_count: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class Trace(BaseModel):
    """A complete execution trace from a single agent run."""

    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    framework: str  # e.g. "aider", "swe-agent", "openhands"
    framework_version: str = ""
    task: str  # description of the task given to the agent
    task_id: str = ""  # optional ID for benchmark alignment
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat()
    )
    config: dict[str, Any] = Field(default_factory=dict)  # framework config snapshot

    events: list[TraceEvent] = Field(default_factory=list)
    summary: Optional[TraceSummary] = None

    # Outcome
    success: Optional[bool] = None
    outcome_notes: str = ""

    def compute_summary(self) -> TraceSummary:
        """Compute summary statistics from events."""
        summary = TraceSummary(
            total_events=len(self.events),
        )

        if self.events:
            start = min(e.start_time for e in self.events)
            end = max(e.end_time for e in self.events)
            summary.total_duration_ms = (end - start) * 1000

        for event in self.events:
            if event.type == EventType.LLM_CALL:
                summary.llm_call_count += 1
                if event.llm_metadata:
                    summary.total_input_tokens += event.llm_metadata.input_tokens
                    summary.total_output_tokens += event.llm_metadata.output_tokens
                    summary.total_tokens += event.llm_metadata.total_tokens
                    if event.llm_metadata.cost_usd:
                        summary.estimated_cost_usd += event.llm_metadata.cost_usd
            elif event.type == EventType.TOOL_CALL:
                summary.tool_call_count += 1
            elif event.type == EventType.RETRY:
                summary.retry_count += 1
            elif event.type == EventType.ERROR:
                summary.error_count += 1

        self.summary = summary
        return summary
