import React, { useState, useEffect, useRef, useCallback } from 'react';
import * as d3 from 'd3';

const API_BASE = '/api';

// ── API Helpers ──────────────────────────────────────────
async function fetchJSON(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`API error: ${res.status}`);
    return res.json();
}

// ── Color Map ────────────────────────────────────────────
const TYPE_COLORS = {
    llm_call: '#3b82f6',
    tool_call: '#10b981',
    planning: '#f59e0b',
    coordination: '#8b5cf6',
    retry: '#ef4444',
    error: '#dc2626',
    user_input: '#06b6d4',
};

const CATEGORY_COLORS = {
    llm: '#3b82f6',
    tool: '#10b981',
    planning: '#f59e0b',
    coordination: '#8b5cf6',
    retry: '#ef4444',
    idle: '#475569',
};

const FRAMEWORK_COLORS = {
    aider: '#3b82f6',
    'swe-agent': '#10b981',
    openhands: '#8b5cf6',
};

// ── Header ───────────────────────────────────────────────
function Header({ activeTab, onTabChange }) {
    const tabs = [
        { id: 'overview', label: '📊 Overview' },
        { id: 'timeline', label: '⏱️ Timeline' },
        { id: 'graph', label: '🔀 Exec Graph' },
        { id: 'bottlenecks', label: '🚨 Bottlenecks' },
        { id: 'compare', label: '⚖️ Compare' },
    ];

    return (
        <header className="header">
            <div className="header-inner">
                <div className="logo">
                    <span className="logo-icon">🔍</span>
                    AgentLens
                </div>
                <nav className="nav-tabs">
                    {tabs.map(tab => (
                        <button
                            key={tab.id}
                            className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
                            onClick={() => onTabChange(tab.id)}
                        >
                            {tab.label}
                        </button>
                    ))}
                </nav>
            </div>
        </header>
    );
}

// ── Trace Selector ───────────────────────────────────────
function TraceSelector({ traces, selectedTrace, onSelect }) {
    if (!traces.length) {
        return (
            <div className="empty-state">
                <div className="empty-state-icon">📭</div>
                <div className="empty-state-title">No Traces Found</div>
                <div className="empty-state-desc">
                    Run <code>agentlens demo</code> to generate sample traces,
                    then <code>agentlens serve --traces ./demo_traces</code>
                </div>
            </div>
        );
    }

    return (
        <div className="trace-selector">
            {traces.map(trace => (
                <div
                    key={trace.filename}
                    className={`trace-card ${selectedTrace === trace.filename ? 'selected' : ''}`}
                    onClick={() => onSelect(trace.filename)}
                >
                    <div className="trace-card-header">
                        <span className={`framework-badge ${trace.framework}`}>
                            {trace.framework}
                        </span>
                        <span className={`success-indicator ${trace.success}`} />
                    </div>
                    <div className="trace-task">{trace.task}</div>
                    <div className="trace-stats">
                        <span className="trace-stat">
                            ⏱️ <span className="trace-stat-value">{(trace.total_duration_ms / 1000).toFixed(1)}s</span>
                        </span>
                        <span className="trace-stat">
                            🔗 <span className="trace-stat-value">{trace.total_events}</span> events
                        </span>
                        <span className="trace-stat">
                            🪙 <span className="trace-stat-value">{trace.total_tokens.toLocaleString()}</span> tokens
                        </span>
                        {trace.estimated_cost_usd > 0 && (
                            <span className="trace-stat">
                                💲 <span className="trace-stat-value">${trace.estimated_cost_usd.toFixed(3)}</span>
                            </span>
                        )}
                    </div>
                </div>
            ))}
        </div>
    );
}

// ── Time Breakdown View ──────────────────────────────────
function TimeBreakdownView({ data }) {
    if (!data) return <div className="loading"><div className="loading-spinner" /> Loading...</div>;

    const categories = Object.entries(data.categories).filter(([_, v]) => v.ms > 0);

    return (
        <div className="card">
            <div className="card-header">
                <span className="card-title">📊 Time Breakdown</span>
                <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    Total: {(data.total_ms / 1000).toFixed(1)}s
                </span>
            </div>
            <div className="breakdown-bars">
                {categories.map(([cat, vals]) => (
                    <div className="breakdown-row" key={cat}>
                        <span className="breakdown-label">{cat}</span>
                        <div className="breakdown-bar-container">
                            <div
                                className={`breakdown-bar ${cat}`}
                                style={{ width: `${Math.max(vals.pct, 2)}%` }}
                            >
                                {vals.pct > 8 && (
                                    <span className="breakdown-value">{vals.pct.toFixed(1)}%</span>
                                )}
                            </div>
                        </div>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: 'var(--text-secondary)', width: '80px', textAlign: 'right' }}>
                            {vals.ms > 1000 ? `${(vals.ms / 1000).toFixed(1)}s` : `${vals.ms.toFixed(0)}ms`}
                        </span>
                    </div>
                ))}
            </div>
            <div className="legend" style={{ marginTop: '1rem' }}>
                {Object.entries(CATEGORY_COLORS).map(([key, color]) => (
                    <span className="legend-item" key={key}>
                        <span className="legend-dot" style={{ background: color }} />
                        {key}
                    </span>
                ))}
            </div>
        </div>
    );
}

// ── Stats View ───────────────────────────────────────────
function StatsView({ data }) {
    if (!data) return null;

    const stats = [
        { label: 'Duration', value: `${data.latency.total_duration_s.toFixed(1)}s` },
        { label: 'Mean Event', value: `${data.latency.mean_event_ms.toFixed(0)}ms` },
        { label: 'P95 Event', value: `${data.latency.p95_event_ms.toFixed(0)}ms` },
        { label: 'Mean LLM', value: `${data.llm_latency.mean_ms.toFixed(0)}ms` },
        { label: 'P95 LLM', value: `${data.llm_latency.p95_ms.toFixed(0)}ms` },
        { label: 'Mean Tool', value: `${data.tool_latency.mean_ms.toFixed(0)}ms` },
        { label: 'Tok/Event', value: data.tokens.per_event.toFixed(0) },
        { label: 'In/Out Ratio', value: `${data.tokens.input_output_ratio.toFixed(1)}x` },
    ];

    return (
        <div className="card">
            <div className="card-header">
                <span className="card-title">📈 Latency Statistics</span>
            </div>
            <div className="stat-grid">
                {stats.map(s => (
                    <div className="stat-item" key={s.label}>
                        <div className="stat-value">{s.value}</div>
                        <div className="stat-label">{s.label}</div>
                    </div>
                ))}
            </div>
        </div>
    );
}

// ── Timeline / Gantt View ────────────────────────────────
function TimelineView({ data }) {
    if (!data || !data.events || !data.events.length) {
        return <div className="loading"><div className="loading-spinner" /> Loading timeline...</div>;
    }

    const events = data.events;
    const minTime = Math.min(...events.map(e => e.start_time));
    const maxTime = Math.max(...events.map(e => e.end_time));
    const totalSpan = maxTime - minTime;

    return (
        <div className="card full-width">
            <div className="card-header">
                <span className="card-title">⏱️ Execution Timeline</span>
                <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    {totalSpan.toFixed(1)}s total
                </span>
            </div>
            <div className="legend">
                {Object.entries(TYPE_COLORS).map(([key, color]) => (
                    <span className="legend-item" key={key}>
                        <span className="legend-dot" style={{ background: color }} />
                        {key.replace('_', ' ')}
                    </span>
                ))}
            </div>
            <div className="timeline-container">
                {events.map((event, i) => {
                    const left = ((event.start_time - minTime) / totalSpan) * 100;
                    const width = Math.max(((event.end_time - event.start_time) / totalSpan) * 100, 0.5);
                    return (
                        <div className="timeline-event" key={i}>
                            <div className="timeline-event-label" title={event.name}>
                                {event.name}
                            </div>
                            <div className="timeline-bar-area">
                                <div
                                    className={`timeline-bar ${event.type}`}
                                    style={{
                                        left: `${left}%`,
                                        width: `${width}%`,
                                        background: TYPE_COLORS[event.type] || '#475569',
                                    }}
                                    title={`${event.name}\n${event.duration_ms.toFixed(0)}ms\n${event.model || ''} ${event.tokens ? event.tokens.total + ' tokens' : ''}`}
                                />
                            </div>
                            <div className="timeline-duration">
                                {event.duration_ms > 1000
                                    ? `${(event.duration_ms / 1000).toFixed(1)}s`
                                    : `${event.duration_ms.toFixed(0)}ms`}
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}

// ── Execution Graph (D3) ─────────────────────────────────
function ExecutionGraph({ data }) {
    const svgRef = useRef(null);
    const containerRef = useRef(null);

    useEffect(() => {
        if (!data || !data.nodes || !data.nodes.length || !svgRef.current) return;

        const container = containerRef.current;
        const width = container.clientWidth;
        const height = Math.max(500, data.nodes.length * 50);

        const svg = d3.select(svgRef.current);
        svg.selectAll('*').remove();
        svg.attr('width', width).attr('height', height);

        // Create a layered layout
        const nodeMap = new Map(data.nodes.map((n, i) => [n.id, { ...n, index: i }]));

        // Position nodes in a vertical flow
        const yStep = height / (data.nodes.length + 1);
        data.nodes.forEach((node, i) => {
            node.x = width / 2 + (Math.random() - 0.5) * 200;
            node.y = yStep * (i + 1);
        });

        // Draw edges
        const linkGroup = svg.append('g');
        data.edges.forEach(edge => {
            const source = data.nodes.find(n => n.id === edge.source);
            const target = data.nodes.find(n => n.id === edge.target);
            if (source && target) {
                linkGroup.append('path')
                    .attr('class', 'graph-link')
                    .attr('d', `M${source.x},${source.y} C${source.x},${(source.y + target.y) / 2} ${target.x},${(source.y + target.y) / 2} ${target.x},${target.y}`)
                    .attr('marker-end', 'url(#arrow)');
            }
        });

        // Arrow marker
        svg.append('defs').append('marker')
            .attr('id', 'arrow')
            .attr('viewBox', '0 0 10 10')
            .attr('refX', 20)
            .attr('refY', 5)
            .attr('markerWidth', 6)
            .attr('markerHeight', 6)
            .attr('orient', 'auto')
            .append('path')
            .attr('d', 'M 0 0 L 10 5 L 0 10 z')
            .attr('fill', 'rgba(255,255,255,0.2)');

        // Draw nodes
        const nodeGroup = svg.selectAll('.graph-node')
            .data(data.nodes)
            .enter()
            .append('g')
            .attr('class', 'graph-node')
            .attr('transform', d => `translate(${d.x}, ${d.y})`);

        // Node circles — size proportional to duration
        const maxDur = Math.max(...data.nodes.map(n => n.duration_ms));
        nodeGroup.append('circle')
            .attr('r', d => Math.max(8, Math.min(25, (d.duration_ms / maxDur) * 25)))
            .attr('fill', d => TYPE_COLORS[d.type] || '#475569');

        // Node labels
        nodeGroup.append('text')
            .attr('x', 30)
            .attr('y', 4)
            .text(d => `${d.label} (${d.duration_ms > 1000 ? (d.duration_ms / 1000).toFixed(1) + 's' : d.duration_ms.toFixed(0) + 'ms'})`)
            .attr('fill', '#e2e8f0')
            .attr('font-size', '12px');

        // Add force simulation for better layout
        const simulation = d3.forceSimulation(data.nodes)
            .force('link', d3.forceLink(data.edges.map(e => ({
                source: data.nodes.findIndex(n => n.id === e.source),
                target: data.nodes.findIndex(n => n.id === e.target),
            }))).distance(80))
            .force('charge', d3.forceManyBody().strength(-200))
            .force('center', d3.forceCenter(width / 2, height / 2))
            .force('y', d3.forceY((d, i) => yStep * (i + 1)).strength(0.3))
            .force('x', d3.forceX(width / 2).strength(0.1))
            .on('tick', () => {
                linkGroup.selectAll('path')
                    .data(data.edges)
                    .attr('d', edge => {
                        const s = data.nodes.find(n => n.id === edge.source);
                        const t = data.nodes.find(n => n.id === edge.target);
                        if (s && t) {
                            return `M${s.x},${s.y} C${s.x},${(s.y + t.y) / 2} ${t.x},${(s.y + t.y) / 2} ${t.x},${t.y}`;
                        }
                        return '';
                    });
                nodeGroup.attr('transform', d => `translate(${d.x}, ${d.y})`);
            });

        return () => simulation.stop();
    }, [data]);

    if (!data) return <div className="loading"><div className="loading-spinner" /> Loading graph...</div>;

    return (
        <div className="card full-width">
            <div className="card-header">
                <span className="card-title">🔀 Execution Graph</span>
            </div>
            <div className="legend">
                {Object.entries(TYPE_COLORS).map(([key, color]) => (
                    <span className="legend-item" key={key}>
                        <span className="legend-dot" style={{ background: color }} />
                        {key.replace('_', ' ')}
                    </span>
                ))}
            </div>
            <div className="graph-container" ref={containerRef}>
                <svg ref={svgRef} />
            </div>
        </div>
    );
}

// ── Bottleneck Report ────────────────────────────────────
function BottleneckReport({ data }) {
    if (!data) return <div className="loading"><div className="loading-spinner" /> Loading bottlenecks...</div>;

    return (
        <div className="card full-width">
            <div className="card-header">
                <span className="card-title">🚨 Bottleneck Report</span>
                <span style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    {data.bottlenecks.length} issues found
                </span>
            </div>
            <div className="bottleneck-list">
                {data.bottlenecks.map((bn, i) => (
                    <div className={`bottleneck-item ${bn.severity}`} key={i}>
                        <div className="bottleneck-header">
                            <span className={`severity-badge ${bn.severity}`}>{bn.severity}</span>
                            <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                                {bn.category}
                            </span>
                        </div>
                        <div className="bottleneck-desc">{bn.description}</div>
                        <div className="bottleneck-suggestion">
                            <span>💡</span> {bn.suggestion}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}

// ── Compare View ─────────────────────────────────────────
function CompareView({ traces }) {
    const [selected, setSelected] = useState([]);
    const [comparison, setComparison] = useState(null);
    const [loading, setLoading] = useState(false);

    const toggleSelect = (filename) => {
        setSelected(prev =>
            prev.includes(filename)
                ? prev.filter(f => f !== filename)
                : [...prev, filename]
        );
    };

    const runComparison = async () => {
        if (selected.length < 2) return;
        setLoading(true);
        try {
            const res = await fetch(`${API_BASE}/compare`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(selected),
            });
            const data = await res.json();
            setComparison(data);
        } catch (err) {
            console.error('Compare failed:', err);
        }
        setLoading(false);
    };

    return (
        <div>
            <div className="card" style={{ marginBottom: '1.5rem' }}>
                <div className="card-header">
                    <span className="card-title">⚖️ Select Traces to Compare</span>
                    <button
                        className="nav-tab active"
                        onClick={runComparison}
                        disabled={selected.length < 2 || loading}
                        style={{ opacity: selected.length < 2 ? 0.5 : 1 }}
                    >
                        {loading ? 'Comparing...' : `Compare (${selected.length})`}
                    </button>
                </div>
                <div className="compare-checkboxes">
                    {traces.map(t => (
                        <label
                            className={`compare-checkbox ${selected.includes(t.filename) ? 'selected' : ''}`}
                            key={t.filename}
                        >
                            <input
                                type="checkbox"
                                checked={selected.includes(t.filename)}
                                onChange={() => toggleSelect(t.filename)}
                            />
                            <span className={`framework-badge ${t.framework}`}>{t.framework}</span>
                            <span style={{ fontSize: '0.85rem' }}>{t.task.substring(0, 30)}...</span>
                        </label>
                    ))}
                </div>
            </div>

            {comparison && (
                <>
                    {/* Summary deltas */}
                    {comparison.deltas && (
                        <div className="card" style={{ marginBottom: '1.5rem' }}>
                            <div className="card-header">
                                <span className="card-title">📊 Comparison Results</span>
                            </div>
                            <div className="stat-grid">
                                <div className="stat-item">
                                    <div className="stat-value" style={{ fontSize: '1.1rem' }}>
                                        {comparison.deltas.faster_framework}
                                    </div>
                                    <div className="stat-label">Faster</div>
                                </div>
                                <div className="stat-item">
                                    <div className="stat-value" style={{ fontSize: '1.1rem' }}>
                                        {Math.abs(comparison.deltas.duration_delta_pct)}%
                                    </div>
                                    <div className="stat-label">Speed Δ</div>
                                </div>
                                <div className="stat-item">
                                    <div className="stat-value" style={{ fontSize: '1.1rem' }}>
                                        {comparison.deltas.more_efficient_framework}
                                    </div>
                                    <div className="stat-label">More Efficient</div>
                                </div>
                                <div className="stat-item">
                                    <div className="stat-value" style={{ fontSize: '1.1rem' }}>
                                        {Math.abs(comparison.deltas.tokens_delta).toLocaleString()}
                                    </div>
                                    <div className="stat-label">Token Δ</div>
                                </div>
                            </div>
                        </div>
                    )}

                    {/* Detailed comparison table */}
                    <div className="card">
                        <div className="card-header">
                            <span className="card-title">📋 Detailed Metrics</span>
                        </div>
                        <table className="compare-table">
                            <thead>
                                <tr>
                                    <th>Metric</th>
                                    {comparison.traces.map((t, i) => (
                                        <th key={i}>{t.framework} ({t.trace_id})</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {[
                                    ['Duration', t => `${(t.total_duration_ms / 1000).toFixed(1)}s`],
                                    ['Events', t => t.total_events],
                                    ['LLM Calls', t => t.llm_call_count],
                                    ['Tool Calls', t => t.tool_call_count],
                                    ['Retries', t => t.retry_count],
                                    ['Total Tokens', t => t.total_tokens.toLocaleString()],
                                    ['Est. Cost', t => `$${t.estimated_cost_usd.toFixed(3)}`],
                                    ['LLM Time %', t => `${t.time_breakdown.categories.llm.pct}%`],
                                    ['Tool Time %', t => `${t.time_breakdown.categories.tool.pct}%`],
                                    ['Idle Time %', t => `${t.time_breakdown.categories.idle.pct}%`],
                                ].map(([label, getter]) => (
                                    <tr key={label}>
                                        <td style={{ fontFamily: 'var(--font-sans)', fontWeight: 500 }}>{label}</td>
                                        {comparison.traces.map((t, i) => (
                                            <td key={i}>{getter(t)}</td>
                                        ))}
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </>
            )}
        </div>
    );
}

// ── Overview Tab ─────────────────────────────────────────
function OverviewTab({ selectedTrace, breakdown, stats }) {
    return (
        <div className="dashboard-grid">
            <TimeBreakdownView data={breakdown} />
            <StatsView data={stats} />
        </div>
    );
}

// ── Main App ─────────────────────────────────────────────
export default function App() {
    const [activeTab, setActiveTab] = useState('overview');
    const [traces, setTraces] = useState([]);
    const [selectedTrace, setSelectedTrace] = useState(null);
    const [breakdown, setBreakdown] = useState(null);
    const [stats, setStats] = useState(null);
    const [timeline, setTimeline] = useState(null);
    const [graph, setGraph] = useState(null);
    const [bottlenecks, setBottlenecks] = useState(null);
    const [loading, setLoading] = useState(true);

    // Load traces list
    useEffect(() => {
        fetchJSON(`${API_BASE}/traces`)
            .then(data => {
                setTraces(data.traces);
                if (data.traces.length > 0) {
                    setSelectedTrace(data.traces[0].filename);
                }
                setLoading(false);
            })
            .catch(err => {
                console.error('Failed to load traces:', err);
                setLoading(false);
            });
    }, []);

    // Load trace data when selection changes
    useEffect(() => {
        if (!selectedTrace) return;

        // Load all data in parallel
        Promise.all([
            fetchJSON(`${API_BASE}/traces/${selectedTrace}/time-breakdown`),
            fetchJSON(`${API_BASE}/traces/${selectedTrace}/stats`),
            fetchJSON(`${API_BASE}/traces/${selectedTrace}/timeline`),
            fetchJSON(`${API_BASE}/traces/${selectedTrace}/graph`),
            fetchJSON(`${API_BASE}/traces/${selectedTrace}/bottlenecks`),
        ]).then(([bd, st, tl, gr, bn]) => {
            setBreakdown(bd);
            setStats(st);
            setTimeline(tl);
            setGraph(gr);
            setBottlenecks(bn);
        }).catch(err => console.error('Failed to load trace data:', err));
    }, [selectedTrace]);

    if (loading) {
        return (
            <div className="app">
                <Header activeTab={activeTab} onTabChange={setActiveTab} />
                <main className="main">
                    <div className="loading"><div className="loading-spinner" /> Loading AgentLens...</div>
                </main>
            </div>
        );
    }

    return (
        <div className="app">
            <Header activeTab={activeTab} onTabChange={setActiveTab} />
            <main className="main">
                {/* Trace Selector */}
                <TraceSelector
                    traces={traces}
                    selectedTrace={selectedTrace}
                    onSelect={setSelectedTrace}
                />

                {/* Tab Content */}
                {activeTab === 'overview' && (
                    <OverviewTab
                        selectedTrace={selectedTrace}
                        breakdown={breakdown}
                        stats={stats}
                    />
                )}

                {activeTab === 'timeline' && (
                    <TimelineView data={timeline} />
                )}

                {activeTab === 'graph' && (
                    <ExecutionGraph data={graph} />
                )}

                {activeTab === 'bottlenecks' && (
                    <BottleneckReport data={bottlenecks} />
                )}

                {activeTab === 'compare' && (
                    <CompareView traces={traces} />
                )}
            </main>
        </div>
    );
}
