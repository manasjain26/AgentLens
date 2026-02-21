"""
AgentLens CLI

Main entry point for the agentlens command-line tool.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich import print as rprint
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agentlens.schema import Trace

app = typer.Typer(
    name="agentlens",
    help="🔍 AgentLens — Systems profiling & visualization for coding agent frameworks",
    add_completion=False,
)
console = Console()


@app.command()
def analyze(
    trace_file: Path = typer.Argument(..., help="Path to a trace JSON file"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Save analysis as JSON"),
    top_k: int = typer.Option(10, "--top-k", "-k", help="Number of bottlenecks to show"),
) -> None:
    """Analyze a trace file and display time breakdown, stats, and bottlenecks."""
    from agentlens.analyzer.bottleneck_detector import detect_bottlenecks
    from agentlens.analyzer.stats import compute_stats
    from agentlens.analyzer.time_breakdown import analyze_time_breakdown

    trace = Trace.model_validate_json(trace_file.read_text())

    # Time breakdown
    breakdown = analyze_time_breakdown(trace)
    bd = breakdown.to_dict()

    rprint(Panel.fit("📊 [bold cyan]Time Breakdown[/bold cyan]", border_style="cyan"))
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Category", style="bold")
    table.add_column("Time (ms)", justify="right")
    table.add_column("Percentage", justify="right")
    for cat, vals in bd["categories"].items():
        pct_bar = "█" * int(vals["pct"] / 5) + "░" * (20 - int(vals["pct"] / 5))
        table.add_row(cat.upper(), f"{vals['ms']:.0f}", f"{pct_bar} {vals['pct']:.1f}%")
    table.add_row("─" * 12, "─" * 10, "─" * 25, style="dim")
    table.add_row("[bold]TOTAL[/bold]", f"[bold]{bd['total_ms']:.0f}[/bold]", "100%")
    console.print(table)
    console.print()

    # Stats
    stats = compute_stats(trace)
    sd = stats.to_dict()
    rprint(Panel.fit("📈 [bold cyan]Latency Statistics[/bold cyan]", border_style="cyan"))
    stats_table = Table(show_header=True, header_style="bold magenta")
    stats_table.add_column("Metric", style="bold")
    stats_table.add_column("Overall", justify="right")
    stats_table.add_column("LLM Calls", justify="right")
    stats_table.add_column("Tool Calls", justify="right")
    stats_table.add_row(
        "Mean (ms)",
        f"{sd['latency']['mean_event_ms']:.0f}",
        f"{sd['llm_latency']['mean_ms']:.0f}",
        f"{sd['tool_latency']['mean_ms']:.0f}",
    )
    stats_table.add_row(
        "Median (ms)",
        f"{sd['latency']['median_event_ms']:.0f}",
        f"{sd['llm_latency']['median_ms']:.0f}",
        f"{sd['tool_latency']['median_ms']:.0f}",
    )
    stats_table.add_row(
        "P95 (ms)",
        f"{sd['latency']['p95_event_ms']:.0f}",
        f"{sd['llm_latency']['p95_ms']:.0f}",
        f"{sd['tool_latency']['p95_ms']:.0f}",
    )
    console.print(stats_table)
    console.print()

    # Bottlenecks
    bottlenecks = detect_bottlenecks(trace, top_k=top_k)
    rprint(Panel.fit("🚨 [bold red]Bottleneck Report[/bold red]", border_style="red"))
    for i, bn in enumerate(bottlenecks, 1):
        severity_color = {"high": "red", "medium": "yellow", "low": "green"}.get(bn.severity, "white")
        rprint(f"  [{severity_color}]{i}. [{bn.severity.upper()}][/{severity_color}] {bn.description}")
        rprint(f"     💡 {bn.suggestion}")
        rprint()

    # Optionally save full analysis
    if output:
        full_analysis = {
            "trace_id": trace.trace_id,
            "framework": trace.framework,
            "task": trace.task,
            "time_breakdown": bd,
            "stats": sd,
            "bottlenecks": [b.to_dict() for b in bottlenecks],
        }
        output.write_text(json.dumps(full_analysis, indent=2))
        rprint(f"[green]✅ Analysis saved to {output}[/green]")


@app.command()
def compare(
    trace_files: list[Path] = typer.Argument(..., help="Two or more trace JSON files to compare"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Save comparison as JSON"),
) -> None:
    """Compare two or more traces side-by-side."""
    from agentlens.analyzer.comparator import compare_traces

    if len(trace_files) < 2:
        rprint("[red]Error: Need at least 2 trace files to compare[/red]")
        raise typer.Exit(1)

    traces = [Trace.model_validate_json(f.read_text()) for f in trace_files]
    result = compare_traces(traces)
    rd = result.to_dict()

    rprint(Panel.fit("⚖️  [bold cyan]Trace Comparison[/bold cyan]", border_style="cyan"))

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="bold")
    for t in rd["traces"]:
        table.add_column(f"{t['framework']} ({t['trace_id']})", justify="right")

    metrics = [
        ("Duration (ms)", "total_duration_ms"),
        ("Events", "total_events"),
        ("LLM Calls", "llm_call_count"),
        ("Tool Calls", "tool_call_count"),
        ("Retries", "retry_count"),
        ("Total Tokens", "total_tokens"),
        ("Est. Cost ($)", "estimated_cost_usd"),
    ]
    for label, key in metrics:
        row = [label] + [str(t[key]) for t in rd["traces"]]
        table.add_row(*row)
    console.print(table)

    if rd["deltas"]:
        rprint(f"\n  ⚡ Faster: [bold green]{rd['deltas']['faster_framework']}[/bold green]"
               f" (Δ {abs(rd['deltas']['duration_delta_ms']):.0f}ms / {abs(rd['deltas']['duration_delta_pct']):.1f}%)")
        rprint(f"  🪙 More efficient: [bold green]{rd['deltas']['more_efficient_framework']}[/bold green]"
               f" (Δ {abs(rd['deltas']['tokens_delta'])} tokens)")

    if output:
        output.write_text(json.dumps(rd, indent=2))
        rprint(f"\n[green]✅ Comparison saved to {output}[/green]")


@app.command()
def demo(
    output_dir: Path = typer.Option(
        Path("./demo_traces"), "--output-dir", "-d", help="Directory to save demo traces"
    ),
) -> None:
    """Generate demo traces for all supported frameworks."""
    from agentlens.mock_data import generate_sample_traces

    output_dir.mkdir(parents=True, exist_ok=True)
    traces = generate_sample_traces()

    for trace in traces:
        filename = f"{trace.framework}_{trace.trace_id[:8]}.json"
        path = output_dir / filename
        path.write_text(trace.model_dump_json(indent=2))
        rprint(f"  ✅ {trace.framework}: {path}")

    rprint(f"\n[green]Generated {len(traces)} demo traces in {output_dir}[/green]")
    rprint(f"\nTry: [cyan]agentlens analyze {output_dir}/<trace>.json[/cyan]")


@app.command()
def serve(
    port: int = typer.Option(8000, "--port", "-p", help="Port for the API server"),
    traces_dir: Optional[Path] = typer.Option(None, "--traces", "-t", help="Directory with trace files"),
    dev: bool = typer.Option(False, "--dev", help="Run in development mode with auto-reload"),
) -> None:
    """Start the AgentLens API server (serves data to the web dashboard)."""
    import uvicorn

    # Set trace directory via environment variable
    import os
    if traces_dir:
        os.environ["AGENTLENS_TRACES_DIR"] = str(traces_dir)

    rprint(f"[cyan]🚀 Starting AgentLens API server on http://localhost:{port}[/cyan]")
    rprint(f"[dim]   Dashboard: http://localhost:5173 (run 'cd dashboard && npm run dev')[/dim]")

    uvicorn.run(
        "agentlens.api:app",
        host="0.0.0.0",
        port=port,
        reload=dev,
    )


@app.command()
def list_traces(
    traces_dir: Path = typer.Argument(
        Path("./demo_traces"), help="Directory with trace files"
    ),
) -> None:
    """List all traces in a directory."""
    if not traces_dir.exists():
        rprint(f"[red]Directory not found: {traces_dir}[/red]")
        raise typer.Exit(1)

    files = sorted(traces_dir.glob("*.json"))
    if not files:
        rprint(f"[yellow]No trace files found in {traces_dir}[/yellow]")
        return

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("#", style="dim")
    table.add_column("Framework", style="bold")
    table.add_column("Task")
    table.add_column("Duration", justify="right")
    table.add_column("Events", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("File")

    for i, f in enumerate(files, 1):
        try:
            trace = Trace.model_validate_json(f.read_text())
            if trace.summary is None:
                trace.compute_summary()
            s = trace.summary
            table.add_row(
                str(i),
                trace.framework,
                trace.task[:40],
                f"{s.total_duration_ms / 1000:.1f}s",
                str(s.total_events),
                str(s.total_tokens),
                f.name,
            )
        except Exception:
            table.add_row(str(i), "?", "?", "?", "?", "?", f.name)

    console.print(table)


if __name__ == "__main__":
    app()
