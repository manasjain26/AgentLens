"""
Trace Comparator

Aligns two or more traces on the same task and computes deltas
in latency, token usage, step count, and other metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agentlens.analyzer.time_breakdown import TimeBreakdown, analyze_time_breakdown
from agentlens.schema import EventType, Trace


@dataclass
class TraceMetrics:
    """Key metrics extracted from a single trace for comparison."""

    framework: str
    trace_id: str
    task: str
    total_duration_ms: float
    total_events: int
    llm_call_count: int
    tool_call_count: int
    retry_count: int
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    time_breakdown: TimeBreakdown
    success: bool | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "framework": self.framework,
            "trace_id": self.trace_id[:8],
            "task": self.task,
            "total_duration_ms": round(self.total_duration_ms, 1),
            "total_events": self.total_events,
            "llm_call_count": self.llm_call_count,
            "tool_call_count": self.tool_call_count,
            "retry_count": self.retry_count,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 4),
            "time_breakdown": self.time_breakdown.to_dict(),
            "success": self.success,
        }


def extract_metrics(trace: Trace) -> TraceMetrics:
    """Extract comparison metrics from a trace."""
    if trace.summary is None:
        trace.compute_summary()

    summary = trace.summary
    breakdown = analyze_time_breakdown(trace)

    return TraceMetrics(
        framework=trace.framework,
        trace_id=trace.trace_id,
        task=trace.task,
        total_duration_ms=summary.total_duration_ms,
        total_events=summary.total_events,
        llm_call_count=summary.llm_call_count,
        tool_call_count=summary.tool_call_count,
        retry_count=summary.retry_count,
        total_input_tokens=summary.total_input_tokens,
        total_output_tokens=summary.total_output_tokens,
        total_tokens=summary.total_tokens,
        estimated_cost_usd=summary.estimated_cost_usd,
        time_breakdown=breakdown,
        success=trace.success,
    )


@dataclass
class ComparisonResult:
    """Result of comparing multiple traces."""

    traces: list[TraceMetrics]
    deltas: dict[str, Any]  # pairwise deltas

    def to_dict(self) -> dict[str, Any]:
        return {
            "traces": [t.to_dict() for t in self.traces],
            "deltas": self.deltas,
        }


def compare_traces(traces: list[Trace]) -> ComparisonResult:
    """Compare two or more traces and compute deltas."""
    metrics_list = [extract_metrics(t) for t in traces]

    deltas: dict[str, Any] = {}

    if len(metrics_list) >= 2:
        # Compute pairwise deltas between first two traces
        a, b = metrics_list[0], metrics_list[1]
        deltas = {
            "duration_delta_ms": round(b.total_duration_ms - a.total_duration_ms, 1),
            "duration_delta_pct": _pct_delta(a.total_duration_ms, b.total_duration_ms),
            "events_delta": b.total_events - a.total_events,
            "llm_calls_delta": b.llm_call_count - a.llm_call_count,
            "tool_calls_delta": b.tool_call_count - a.tool_call_count,
            "tokens_delta": b.total_tokens - a.total_tokens,
            "tokens_delta_pct": _pct_delta(float(a.total_tokens), float(b.total_tokens)),
            "cost_delta_usd": round(b.estimated_cost_usd - a.estimated_cost_usd, 4),
            "faster_framework": a.framework if a.total_duration_ms < b.total_duration_ms else b.framework,
            "more_efficient_framework": a.framework if a.total_tokens < b.total_tokens else b.framework,
        }

        # Time breakdown comparison
        deltas["time_breakdown_comparison"] = {
            "llm_pct": {
                a.framework: round(a.time_breakdown.llm_pct, 1),
                b.framework: round(b.time_breakdown.llm_pct, 1),
            },
            "tool_pct": {
                a.framework: round(a.time_breakdown.tool_pct, 1),
                b.framework: round(b.time_breakdown.tool_pct, 1),
            },
            "idle_pct": {
                a.framework: round(a.time_breakdown.idle_pct, 1),
                b.framework: round(b.time_breakdown.idle_pct, 1),
            },
        }

    return ComparisonResult(traces=metrics_list, deltas=deltas)


def _pct_delta(a: float, b: float) -> float:
    """Compute percentage change from a to b."""
    if a == 0:
        return 0.0
    return round((b - a) / a * 100, 1)
