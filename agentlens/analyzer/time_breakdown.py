"""
Time Breakdown Analyzer

Aggregates event times by category (LLM, tool, planning, coordination, idle)
and computes percentage breakdowns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agentlens.schema import EventType, Trace


@dataclass
class TimeBreakdown:
    """Aggregated time breakdown by event category."""

    total_ms: float = 0.0
    llm_ms: float = 0.0
    tool_ms: float = 0.0
    planning_ms: float = 0.0
    coordination_ms: float = 0.0
    retry_ms: float = 0.0
    error_ms: float = 0.0
    idle_ms: float = 0.0  # gaps between events (waiting)

    @property
    def llm_pct(self) -> float:
        return (self.llm_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    @property
    def tool_pct(self) -> float:
        return (self.tool_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    @property
    def planning_pct(self) -> float:
        return (self.planning_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    @property
    def coordination_pct(self) -> float:
        return (self.coordination_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    @property
    def retry_pct(self) -> float:
        return (self.retry_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    @property
    def idle_pct(self) -> float:
        return (self.idle_ms / self.total_ms * 100) if self.total_ms > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_ms": round(self.total_ms, 1),
            "categories": {
                "llm": {"ms": round(self.llm_ms, 1), "pct": round(self.llm_pct, 1)},
                "tool": {"ms": round(self.tool_ms, 1), "pct": round(self.tool_pct, 1)},
                "planning": {"ms": round(self.planning_ms, 1), "pct": round(self.planning_pct, 1)},
                "coordination": {"ms": round(self.coordination_ms, 1), "pct": round(self.coordination_pct, 1)},
                "retry": {"ms": round(self.retry_ms, 1), "pct": round(self.retry_pct, 1)},
                "idle": {"ms": round(self.idle_ms, 1), "pct": round(self.idle_pct, 1)},
            },
        }


def analyze_time_breakdown(trace: Trace) -> TimeBreakdown:
    """Compute a time breakdown for a trace."""
    breakdown = TimeBreakdown()

    if not trace.events:
        return breakdown

    # Sort events by start time
    sorted_events = sorted(trace.events, key=lambda e: e.start_time)

    # Total wall-clock time
    trace_start = sorted_events[0].start_time
    trace_end = max(e.end_time for e in sorted_events)
    breakdown.total_ms = (trace_end - trace_start) * 1000

    # Aggregate by type
    active_time_ms = 0.0
    for event in sorted_events:
        duration = event.duration_ms
        match event.type:
            case EventType.LLM_CALL:
                breakdown.llm_ms += duration
            case EventType.TOOL_CALL:
                breakdown.tool_ms += duration
            case EventType.PLANNING:
                breakdown.planning_ms += duration
            case EventType.COORDINATION:
                breakdown.coordination_ms += duration
            case EventType.RETRY:
                breakdown.retry_ms += duration
            case EventType.ERROR:
                breakdown.error_ms += duration
            case _:
                pass  # user_input doesn't count as active time
        active_time_ms += duration

    # Idle time = total wall-clock - sum of all event durations
    # This captures gaps between events (network waits, scheduling, etc.)
    breakdown.idle_ms = max(0, breakdown.total_ms - active_time_ms)

    return breakdown


def per_step_breakdown(trace: Trace) -> list[dict[str, Any]]:
    """Return a per-event breakdown for timeline visualization."""
    results = []
    for event in sorted(trace.events, key=lambda e: e.start_time):
        entry: dict[str, Any] = {
            "event_id": event.event_id,
            "parent_id": event.parent_id,
            "type": event.type.value,
            "name": event.name,
            "start_time": event.start_time,
            "end_time": event.end_time,
            "duration_ms": round(event.duration_ms, 1),
        }
        if event.llm_metadata:
            entry["tokens"] = {
                "input": event.llm_metadata.input_tokens,
                "output": event.llm_metadata.output_tokens,
                "total": event.llm_metadata.total_tokens,
            }
            entry["model"] = event.llm_metadata.model
        if event.tool_metadata:
            entry["tool"] = event.tool_metadata.tool_name
            entry["command"] = event.tool_metadata.command
        results.append(entry)
    return results
