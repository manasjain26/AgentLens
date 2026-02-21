"""
Graph Builder

Builds a DAG (Directed Acyclic Graph) from trace events based on
parent-child relationships, for visualization in the dashboard.
"""

from __future__ import annotations

from typing import Any

from agentlens.schema import Trace, TraceEvent


def build_execution_graph(trace: Trace) -> dict[str, Any]:
    """
    Build a D3.js-compatible execution graph from trace events.

    Returns a dict with:
        - nodes: list of node objects
        - edges: list of edge objects (source -> target)
    """
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    for event in trace.events:
        node = {
            "id": event.event_id,
            "label": _truncate(event.name, 40),
            "type": event.type.value,
            "duration_ms": round(event.duration_ms, 1),
            "start_time": event.start_time,
            "end_time": event.end_time,
        }

        # Add type-specific details
        if event.llm_metadata:
            node["model"] = event.llm_metadata.model
            node["tokens"] = event.llm_metadata.total_tokens
            node["cost_usd"] = event.llm_metadata.cost_usd
        if event.tool_metadata:
            node["tool"] = event.tool_metadata.tool_name
            node["command"] = _truncate(event.tool_metadata.command, 60)
            node["exit_code"] = event.tool_metadata.exit_code

        nodes.append(node)

        # Add edge from parent
        if event.parent_id:
            edges.append({
                "source": event.parent_id,
                "target": event.event_id,
            })

    # If no parent-child relationships exist, build a sequential chain
    if not edges and len(nodes) > 1:
        sorted_events = sorted(trace.events, key=lambda e: e.start_time)
        for i in range(len(sorted_events) - 1):
            edges.append({
                "source": sorted_events[i].event_id,
                "target": sorted_events[i + 1].event_id,
            })

    return {"nodes": nodes, "edges": edges}


def build_token_flow(trace: Trace) -> dict[str, Any]:
    """
    Build a Sankey diagram data structure for token flow visualization.

    Shows token flow: Input Tokens → LLM Call → Output Tokens
    grouped by step and model.
    """
    sankey_nodes: list[dict[str, Any]] = []
    sankey_links: list[dict[str, Any]] = []

    node_index: dict[str, int] = {}

    def get_or_create_node(name: str, category: str = "") -> int:
        if name not in node_index:
            node_index[name] = len(sankey_nodes)
            sankey_nodes.append({"name": name, "category": category})
        return node_index[name]

    # Source node
    input_idx = get_or_create_node("Total Input Tokens", "input")

    llm_events = [e for e in trace.events if e.llm_metadata and e.llm_metadata.total_tokens > 0]

    for event in llm_events:
        meta = event.llm_metadata
        step_name = _truncate(event.name, 30)
        step_idx = get_or_create_node(step_name, "llm")

        # Input → LLM step
        sankey_links.append({
            "source": input_idx,
            "target": step_idx,
            "value": meta.input_tokens,
        })

        # LLM step → Output
        output_idx = get_or_create_node("Total Output Tokens", "output")
        sankey_links.append({
            "source": step_idx,
            "target": output_idx,
            "value": meta.output_tokens,
        })

    return {"nodes": sankey_nodes, "links": sankey_links}


def _truncate(s: str, max_len: int) -> str:
    """Truncate a string to max_len, adding ellipsis if needed."""
    return s if len(s) <= max_len else s[: max_len - 3] + "..."
