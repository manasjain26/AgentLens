"""
AgentLens FastAPI Server

REST API that serves trace data to the web dashboard.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from agentlens.analyzer.bottleneck_detector import detect_bottlenecks
from agentlens.analyzer.comparator import compare_traces
from agentlens.analyzer.graph_builder import build_execution_graph, build_token_flow
from agentlens.analyzer.stats import compute_stats
from agentlens.analyzer.time_breakdown import (
    analyze_time_breakdown,
    per_step_breakdown,
)
from agentlens.schema import Trace

# Resolve dashboard HTML path
_DASHBOARD_HTML = Path(__file__).parent / "dashboard" / "index.html"

app = FastAPI(
    title="AgentLens API",
    description="Systems profiling & visualization API for coding agent frameworks",
    version="0.1.0",
)

# Allow dashboard to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    """Serve the AgentLens dashboard."""
    if _DASHBOARD_HTML.exists():
        return HTMLResponse(_DASHBOARD_HTML.read_text())
    return HTMLResponse("<h1>AgentLens</h1><p>Dashboard not found. Visit <a href='/docs'>/docs</a> for the API.</p>")


def _get_traces_dir() -> Path:
    """Get the traces directory from env or default."""
    traces_dir = os.environ.get("AGENTLENS_TRACES_DIR", "./demo_traces")
    return Path(traces_dir)


def _load_trace(filename: str) -> Trace:
    """Load a trace file by filename."""
    traces_dir = _get_traces_dir()
    filepath = traces_dir / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail=f"Trace not found: {filename}")
    return Trace.model_validate_json(filepath.read_text())


@app.get("/api/traces")
def list_traces(framework: Optional[str] = Query(None)):
    """List all available traces."""
    traces_dir = _get_traces_dir()
    if not traces_dir.exists():
        return {"traces": []}

    results = []
    for f in sorted(traces_dir.glob("*.json")):
        try:
            trace = Trace.model_validate_json(f.read_text())
            if trace.summary is None:
                trace.compute_summary()

            if framework and trace.framework != framework:
                continue

            s = trace.summary
            results.append({
                "filename": f.name,
                "trace_id": trace.trace_id,
                "framework": trace.framework,
                "task": trace.task,
                "timestamp": trace.timestamp,
                "total_duration_ms": s.total_duration_ms if s else 0,
                "total_events": s.total_events if s else 0,
                "total_tokens": s.total_tokens if s else 0,
                "estimated_cost_usd": s.estimated_cost_usd if s else 0,
                "success": trace.success,
            })
        except Exception:
            continue

    return {"traces": results}


@app.get("/api/traces/{filename}")
def get_trace(filename: str):
    """Get full trace data."""
    trace = _load_trace(filename)
    return trace.model_dump()


@app.get("/api/traces/{filename}/time-breakdown")
def get_time_breakdown(filename: str):
    """Get time breakdown analysis for a trace."""
    trace = _load_trace(filename)
    breakdown = analyze_time_breakdown(trace)
    return breakdown.to_dict()


@app.get("/api/traces/{filename}/timeline")
def get_timeline(filename: str):
    """Get per-step timeline data for Gantt chart visualization."""
    trace = _load_trace(filename)
    return {"events": per_step_breakdown(trace)}


@app.get("/api/traces/{filename}/graph")
def get_execution_graph(filename: str):
    """Get execution graph (DAG) for visualization."""
    trace = _load_trace(filename)
    return build_execution_graph(trace)


@app.get("/api/traces/{filename}/tokens")
def get_token_flow(filename: str):
    """Get token flow data for Sankey diagram."""
    trace = _load_trace(filename)
    return build_token_flow(trace)


@app.get("/api/traces/{filename}/stats")
def get_stats(filename: str):
    """Get statistical analysis for a trace."""
    trace = _load_trace(filename)
    stats = compute_stats(trace)
    return stats.to_dict()


@app.get("/api/traces/{filename}/bottlenecks")
def get_bottlenecks(filename: str, top_k: int = Query(10)):
    """Get bottleneck analysis for a trace."""
    trace = _load_trace(filename)
    bottlenecks = detect_bottlenecks(trace, top_k=top_k)
    return {"bottlenecks": [b.to_dict() for b in bottlenecks]}


@app.post("/api/compare")
def compare_traces_api(filenames: list[str]):
    """Compare multiple traces."""
    if len(filenames) < 2:
        raise HTTPException(400, "Need at least 2 traces to compare")

    traces = [_load_trace(f) for f in filenames]
    result = compare_traces(traces)
    return result.to_dict()


@app.get("/api/frameworks")
def get_frameworks():
    """Get list of frameworks in the trace store."""
    traces_dir = _get_traces_dir()
    if not traces_dir.exists():
        return {"frameworks": []}

    frameworks = set()
    for f in traces_dir.glob("*.json"):
        try:
            trace = Trace.model_validate_json(f.read_text())
            frameworks.add(trace.framework)
        except Exception:
            continue

    return {"frameworks": sorted(frameworks)}
