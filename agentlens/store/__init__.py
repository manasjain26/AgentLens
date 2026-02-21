"""
AgentLens Trace Store

Handles saving, loading, indexing, and querying of trace data.
Supports JSON file storage with optional SQLite indexing.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Optional

from agentlens.schema import Trace

DEFAULT_STORE_DIR = Path.home() / ".agentlens" / "traces"


class TraceStore:
    """Manages persistent storage of agent execution traces."""

    def __init__(self, store_dir: Optional[Path] = None):
        self.store_dir = store_dir or DEFAULT_STORE_DIR
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.store_dir / "index.db"
        self._init_db()

    def _init_db(self) -> None:
        """Initialize SQLite index for fast querying."""
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS traces (
                trace_id TEXT PRIMARY KEY,
                framework TEXT NOT NULL,
                task TEXT NOT NULL,
                task_id TEXT,
                timestamp TEXT NOT NULL,
                total_duration_ms REAL,
                total_events INTEGER,
                llm_call_count INTEGER,
                tool_call_count INTEGER,
                total_tokens INTEGER,
                estimated_cost_usd REAL,
                success INTEGER,
                file_path TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()

    def save(self, trace: Trace) -> Path:
        """Save a trace to the store. Returns the file path."""
        # Compute summary if not present
        if trace.summary is None:
            trace.compute_summary()

        # Write JSON file
        filename = f"{trace.framework}_{trace.trace_id[:8]}_{trace.timestamp[:10]}.json"
        file_path = self.store_dir / filename
        file_path.write_text(trace.model_dump_json(indent=2))

        # Index in SQLite
        conn = sqlite3.connect(str(self.db_path))
        summary = trace.summary
        conn.execute(
            """
            INSERT OR REPLACE INTO traces
            (trace_id, framework, task, task_id, timestamp,
             total_duration_ms, total_events, llm_call_count,
             tool_call_count, total_tokens, estimated_cost_usd,
             success, file_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace.trace_id,
                trace.framework,
                trace.task,
                trace.task_id,
                trace.timestamp,
                summary.total_duration_ms if summary else 0,
                summary.total_events if summary else 0,
                summary.llm_call_count if summary else 0,
                summary.tool_call_count if summary else 0,
                summary.total_tokens if summary else 0,
                summary.estimated_cost_usd if summary else 0,
                1 if trace.success else (0 if trace.success is False else None),
                str(file_path),
            ),
        )
        conn.commit()
        conn.close()

        return file_path

    def load(self, trace_id: str) -> Optional[Trace]:
        """Load a trace by its ID."""
        conn = sqlite3.connect(str(self.db_path))
        row = conn.execute(
            "SELECT file_path FROM traces WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        conn.close()

        if row is None:
            return None

        file_path = Path(row[0])
        if not file_path.exists():
            return None

        return Trace.model_validate_json(file_path.read_text())

    def load_from_file(self, file_path: str | Path) -> Trace:
        """Load a trace directly from a JSON file."""
        path = Path(file_path)
        return Trace.model_validate_json(path.read_text())

    def list_traces(
        self,
        framework: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        """List traces in the store, optionally filtered by framework."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row

        query = "SELECT * FROM traces"
        params: list = []

        if framework:
            query += " WHERE framework = ?"
            params.append(framework)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        conn.close()

        return [dict(row) for row in rows]

    def delete(self, trace_id: str) -> bool:
        """Delete a trace by its ID."""
        conn = sqlite3.connect(str(self.db_path))
        row = conn.execute(
            "SELECT file_path FROM traces WHERE trace_id = ?", (trace_id,)
        ).fetchone()

        if row is None:
            conn.close()
            return False

        file_path = Path(row[0])
        if file_path.exists():
            file_path.unlink()

        conn.execute("DELETE FROM traces WHERE trace_id = ?", (trace_id,))
        conn.commit()
        conn.close()
        return True
