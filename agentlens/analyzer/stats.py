"""
Statistics Module

Computes summary statistics: median latency, p95 latency,
token efficiency, and other aggregate metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from agentlens.schema import EventType, Trace


@dataclass
class TraceStats:
    """Summary statistics for a trace."""

    # Latency stats
    total_duration_s: float = 0.0
    mean_event_duration_ms: float = 0.0
    median_event_duration_ms: float = 0.0
    p95_event_duration_ms: float = 0.0
    p99_event_duration_ms: float = 0.0

    # LLM-specific latency
    mean_llm_duration_ms: float = 0.0
    median_llm_duration_ms: float = 0.0
    p95_llm_duration_ms: float = 0.0

    # Tool-specific latency
    mean_tool_duration_ms: float = 0.0
    median_tool_duration_ms: float = 0.0
    p95_tool_duration_ms: float = 0.0

    # Token efficiency
    tokens_per_event: float = 0.0
    input_to_output_ratio: float = 0.0

    # Throughput
    events_per_second: float = 0.0
    llm_calls_per_minute: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "latency": {
                "total_duration_s": round(self.total_duration_s, 2),
                "mean_event_ms": round(self.mean_event_duration_ms, 1),
                "median_event_ms": round(self.median_event_duration_ms, 1),
                "p95_event_ms": round(self.p95_event_duration_ms, 1),
                "p99_event_ms": round(self.p99_event_duration_ms, 1),
            },
            "llm_latency": {
                "mean_ms": round(self.mean_llm_duration_ms, 1),
                "median_ms": round(self.median_llm_duration_ms, 1),
                "p95_ms": round(self.p95_llm_duration_ms, 1),
            },
            "tool_latency": {
                "mean_ms": round(self.mean_tool_duration_ms, 1),
                "median_ms": round(self.median_tool_duration_ms, 1),
                "p95_ms": round(self.p95_tool_duration_ms, 1),
            },
            "tokens": {
                "per_event": round(self.tokens_per_event, 1),
                "input_output_ratio": round(self.input_to_output_ratio, 2),
            },
            "throughput": {
                "events_per_second": round(self.events_per_second, 2),
                "llm_calls_per_minute": round(self.llm_calls_per_minute, 2),
            },
        }


def compute_stats(trace: Trace) -> TraceStats:
    """Compute summary statistics for a trace."""
    stats = TraceStats()

    if not trace.events:
        return stats

    durations = np.array([e.duration_ms for e in trace.events])
    llm_durations = np.array([e.duration_ms for e in trace.events if e.type == EventType.LLM_CALL])
    tool_durations = np.array([e.duration_ms for e in trace.events if e.type == EventType.TOOL_CALL])

    # Overall
    sorted_events = sorted(trace.events, key=lambda e: e.start_time)
    trace_start = sorted_events[0].start_time
    trace_end = max(e.end_time for e in sorted_events)
    stats.total_duration_s = trace_end - trace_start

    stats.mean_event_duration_ms = float(np.mean(durations))
    stats.median_event_duration_ms = float(np.median(durations))
    stats.p95_event_duration_ms = float(np.percentile(durations, 95))
    stats.p99_event_duration_ms = float(np.percentile(durations, 99))

    # LLM latency
    if len(llm_durations) > 0:
        stats.mean_llm_duration_ms = float(np.mean(llm_durations))
        stats.median_llm_duration_ms = float(np.median(llm_durations))
        stats.p95_llm_duration_ms = float(np.percentile(llm_durations, 95))

    # Tool latency
    if len(tool_durations) > 0:
        stats.mean_tool_duration_ms = float(np.mean(tool_durations))
        stats.median_tool_duration_ms = float(np.median(tool_durations))
        stats.p95_tool_duration_ms = float(np.percentile(tool_durations, 95))

    # Token stats
    if trace.summary is None:
        trace.compute_summary()
    summary = trace.summary
    if summary and summary.total_tokens > 0:
        stats.tokens_per_event = summary.total_tokens / max(len(trace.events), 1)
        if summary.total_output_tokens > 0:
            stats.input_to_output_ratio = summary.total_input_tokens / summary.total_output_tokens

    # Throughput
    if stats.total_duration_s > 0:
        stats.events_per_second = len(trace.events) / stats.total_duration_s
        llm_count = len([e for e in trace.events if e.type == EventType.LLM_CALL])
        stats.llm_calls_per_minute = llm_count / stats.total_duration_s * 60

    return stats
