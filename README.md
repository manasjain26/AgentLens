# 🔍 AgentLens

**A systems profiling & visualization tool for coding agent frameworks**

AgentLens instruments coding agent executions (Aider, SWE-agent, OpenHands), captures structured trace events, and renders interactive dashboards for bottleneck analysis and framework comparison.

## Quick Start

### 1. Install (using uv)

```bash
cd "Course Project"
uv venv && uv sync
```

### 2. Generate Demo Traces

```bash
uv run agentlens demo --output-dir ./demo_traces
```

### 3. Analyze a Trace (CLI)

```bash
uv run agentlens analyze ./demo_traces/<trace>.json
```

### 4. Compare Two Traces

```bash
uv run agentlens compare ./demo_traces/aider_*.json ./demo_traces/swe-agent_*.json
```

### 5. Launch Dashboard

```bash
uv run agentlens serve --traces ./demo_traces
```

Open http://localhost:8000 — the dashboard is served directly, no npm needed.

## Architecture

```
agentlens/
├── schema.py              # Trace event Pydantic models
├── mock_data.py           # Realistic trace generator
├── api.py                 # FastAPI REST API
├── adapters/
│   ├── __init__.py        # BaseAdapter class
│   ├── aider_adapter.py   # Aider instrumentation
│   └── sweagent_adapter.py# SWE-agent instrumentation
├── analyzer/
│   ├── time_breakdown.py  # Time category analysis
│   ├── bottleneck_detector.py  # Bottleneck detection
│   ├── comparator.py      # Multi-trace comparison
│   ├── graph_builder.py   # Execution DAG builder
│   └── stats.py           # Percentile statistics
├── store/
│   └── __init__.py        # JSON + SQLite trace store
├── cli/
│   └── main.py            # Typer CLI commands
└── dashboard/
    └── src/
        ├── App.jsx        # Dashboard views
        └── index.css      # Design system
```

## Dashboard Views

| View | Description |
|------|-------------|
| **Overview** | Time breakdown bars + latency statistics |
| **Timeline** | Gantt chart of all events on a time axis |
| **Exec Graph** | Interactive D3.js execution DAG |
| **Bottlenecks** | Ranked list of issues with optimization suggestions |
| **Compare** | Side-by-side multi-trace comparison |

## Instrumenting Real Agents

### Aider
```python
from agentlens.adapters.aider_adapter import AiderAdapter
from agentlens.store import TraceStore

adapter = AiderAdapter(task="Fix auth bug")
adapter.instrument()
# ... run aider normally ...
trace = adapter.finalize(success=True)
TraceStore().save(trace)
adapter.uninstrument()
```

### SWE-agent
```python
from agentlens.adapters.sweagent_adapter import SWEAgentAdapter

adapter = SWEAgentAdapter(task="Fix django issue")
adapter.instrument()
# ... run swe-agent ...
trace = adapter.finalize(success=True)
```

## Team

CSE 291P Course Project — UCSD Winter 2026
