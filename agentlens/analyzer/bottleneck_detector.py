"""
Bottleneck Detector

Identifies the top-K slowest events, most token-hungry calls,
unnecessary retries, and idle gaps in agent execution.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agentlens.schema import EventType, Trace, TraceEvent


@dataclass
class Bottleneck:
    """A detected bottleneck in the agent execution."""

    category: str  # "slow_event", "high_tokens", "retry_storm", "idle_gap"
    severity: str  # "high", "medium", "low"
    event_id: str | None
    description: str
    value: float  # the metric value (ms, tokens, count)
    suggestion: str  # optimization recommendation

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "severity": self.severity,
            "event_id": self.event_id,
            "description": self.description,
            "value": round(self.value, 1),
            "suggestion": self.suggestion,
        }


def detect_bottlenecks(trace: Trace, top_k: int = 10) -> list[Bottleneck]:
    """Analyze a trace and return detected bottlenecks, sorted by severity."""
    bottlenecks: list[Bottleneck] = []

    if not trace.events:
        return bottlenecks

    sorted_events = sorted(trace.events, key=lambda e: e.start_time)
    total_ms = (max(e.end_time for e in sorted_events) - sorted_events[0].start_time) * 1000

    # 1. Slowest events
    by_duration = sorted(trace.events, key=lambda e: e.duration_ms, reverse=True)
    for event in by_duration[:top_k]:
        pct = (event.duration_ms / total_ms * 100) if total_ms > 0 else 0
        if pct >= 20:
            severity = "high"
        elif pct >= 10:
            severity = "medium"
        else:
            severity = "low"

        suggestion = _suggest_for_slow_event(event)
        bottlenecks.append(
            Bottleneck(
                category="slow_event",
                severity=severity,
                event_id=event.event_id,
                description=f"{event.name} took {event.duration_ms:.0f}ms ({pct:.1f}% of total)",
                value=event.duration_ms,
                suggestion=suggestion,
            )
        )

    # 2. High token consumers
    llm_events = [e for e in trace.events if e.type == EventType.LLM_CALL and e.llm_metadata]
    by_tokens = sorted(llm_events, key=lambda e: e.llm_metadata.total_tokens, reverse=True)
    for event in by_tokens[:5]:
        meta = event.llm_metadata
        bottlenecks.append(
            Bottleneck(
                category="high_tokens",
                severity="medium" if meta.total_tokens > 4000 else "low",
                event_id=event.event_id,
                description=f"{event.name}: {meta.input_tokens} input + {meta.output_tokens} output = {meta.total_tokens} total tokens",
                value=float(meta.total_tokens),
                suggestion=_suggest_for_high_tokens(event),
            )
        )

    # 3. Retry storms (consecutive retries)
    retry_events = [e for e in trace.events if e.type == EventType.RETRY]
    if len(retry_events) >= 2:
        total_retry_ms = sum(e.duration_ms for e in retry_events)
        bottlenecks.append(
            Bottleneck(
                category="retry_storm",
                severity="high" if len(retry_events) >= 4 else "medium",
                event_id=retry_events[0].event_id,
                description=f"{len(retry_events)} retries detected, consuming {total_retry_ms:.0f}ms total",
                value=total_retry_ms,
                suggestion="Consider caching previous outputs to avoid redundant LLM calls during retries. "
                "Check if error handling can short-circuit earlier.",
            )
        )

    # 4. Idle gaps
    for i in range(len(sorted_events) - 1):
        gap_ms = (sorted_events[i + 1].start_time - sorted_events[i].end_time) * 1000
        if gap_ms > 1000:  # gaps > 1 second
            pct = (gap_ms / total_ms * 100) if total_ms > 0 else 0
            bottlenecks.append(
                Bottleneck(
                    category="idle_gap",
                    severity="medium" if gap_ms > 3000 else "low",
                    event_id=sorted_events[i].event_id,
                    description=f"Idle gap of {gap_ms:.0f}ms ({pct:.1f}%) after '{sorted_events[i].name}'",
                    value=gap_ms,
                    suggestion="Investigate if this gap is due to network latency, API rate limiting, "
                    "or unnecessary synchronization. Consider parallelizing independent operations.",
                )
            )

    # Sort by severity (high first) then by value (descending)
    severity_order = {"high": 0, "medium": 1, "low": 2}
    bottlenecks.sort(key=lambda b: (severity_order.get(b.severity, 3), -b.value))

    return bottlenecks[:top_k]


def _suggest_for_slow_event(event: TraceEvent) -> str:
    """Generate optimization suggestion for a slow event."""
    if event.type == EventType.LLM_CALL:
        suggestions = [
            "Consider using a faster/smaller model for this step.",
            "Reduce context length by being more selective about included files.",
            "Enable prompt caching if the provider supports it.",
        ]
        if event.llm_metadata and event.llm_metadata.input_tokens > 4000:
            suggestions.insert(0, "Large input context detected — trim unnecessary code from the prompt.")
        return " ".join(suggestions[:2])
    elif event.type == EventType.TOOL_CALL:
        return (
            "Tool execution is slow. Consider caching results for repeated queries, "
            "or using more targeted commands (e.g., specific file paths instead of recursive searches)."
        )
    return "Review this step for optimization opportunities."


def _suggest_for_high_tokens(event: TraceEvent) -> str:
    """Generate suggestion for high token usage."""
    meta = event.llm_metadata
    if meta and meta.input_tokens > meta.output_tokens * 3:
        return (
            "This call has disproportionately high input tokens. "
            "Consider using a repo map or summarization to reduce context size."
        )
    return "Optimize prompt engineering to reduce token consumption."
