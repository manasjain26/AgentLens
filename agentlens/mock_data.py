"""
Mock Trace Generator

Generates realistic mock traces for testing and demonstration.
Produces traces that simulate Aider and SWE-agent behavior patterns.
"""

from __future__ import annotations

import random
import time
import uuid
from typing import Any

from agentlens.schema import (
    EventType,
    LLMMetadata,
    ToolMetadata,
    Trace,
    TraceEvent,
)


def _make_event(
    event_type: EventType,
    name: str,
    start: float,
    duration_s: float,
    parent_id: str | None = None,
    llm_meta: dict[str, Any] | None = None,
    tool_meta: dict[str, Any] | None = None,
) -> TraceEvent:
    """Helper to create a trace event."""
    end = start + duration_s
    return TraceEvent(
        event_id=str(uuid.uuid4()),
        parent_id=parent_id,
        type=event_type,
        name=name,
        start_time=start,
        end_time=end,
        duration_ms=duration_s * 1000,
        llm_metadata=LLMMetadata(**llm_meta) if llm_meta else None,
        tool_metadata=ToolMetadata(**tool_meta) if tool_meta else None,
    )


def generate_aider_trace(
    task: str = "Refactor auth module to use JWT tokens",
    success: bool = True,
    seed: int | None = None,
) -> Trace:
    """
    Generate a realistic mock trace simulating Aider's behavior.

    Aider pattern: repo-map → plan → edit (LLM) → apply → test → iterate
    """
    if seed is not None:
        random.seed(seed)

    base_time = time.time() - 60  # pretend it ran 60s ago
    t = base_time
    events: list[TraceEvent] = []

    # Step 1: Repo map generation (coordination)
    e = _make_event(EventType.COORDINATION, "Generate repo map", t, 0.8 + random.random() * 0.5)
    events.append(e)
    t = e.end_time + 0.1

    # Step 2: Initial planning LLM call
    e = _make_event(
        EventType.LLM_CALL, "Plan changes (GPT-4o)", t, 3.5 + random.random() * 2,
        llm_meta={
            "model": "gpt-4o", "provider": "openai",
            "input_tokens": 2800 + random.randint(0, 500),
            "output_tokens": 600 + random.randint(0, 200),
            "total_tokens": 3400 + random.randint(0, 700),
            "cost_usd": 0.035,
        },
    )
    events.append(e)
    plan_id = e.event_id
    t = e.end_time + 0.2

    # Steps 3-5: File edits (2-3 files)
    files = ["src/auth/jwt.py", "src/auth/middleware.py", "src/auth/models.py"]
    for i, filename in enumerate(files[:random.randint(2, 3)]):
        # LLM generates edit
        e = _make_event(
            EventType.LLM_CALL, f"Generate edit: {filename}", t, 2.0 + random.random() * 3,
            parent_id=plan_id,
            llm_meta={
                "model": "gpt-4o", "provider": "openai",
                "input_tokens": 1500 + random.randint(0, 1000),
                "output_tokens": 400 + random.randint(0, 300),
                "total_tokens": 1900 + random.randint(0, 1300),
                "cost_usd": 0.02 + random.random() * 0.01,
            },
        )
        events.append(e)
        edit_id = e.event_id
        t = e.end_time + 0.1

        # Apply edit (tool call)
        e = _make_event(
            EventType.TOOL_CALL, f"Apply edit to {filename}", t, 0.1 + random.random() * 0.2,
            parent_id=edit_id,
            tool_meta={"tool_name": "file_edit", "command": f"apply_diff {filename}", "exit_code": 0},
        )
        events.append(e)
        t = e.end_time + 0.1

    # Step 6: Run tests
    e = _make_event(
        EventType.TOOL_CALL, "Run tests: pytest tests/auth/", t, 2.0 + random.random() * 3,
        tool_meta={"tool_name": "bash", "command": "pytest tests/auth/ -v", "exit_code": 0 if success else 1},
    )
    events.append(e)
    test_id = e.event_id
    t = e.end_time + 0.1

    # Step 7: If test failed, retry cycle
    if not success or random.random() < 0.3:
        # Retry: LLM analyzes failure
        e = _make_event(
            EventType.RETRY, "Retry: analyze test failure", t, 3.0 + random.random() * 2,
            parent_id=test_id,
            llm_meta={
                "model": "gpt-4o", "provider": "openai",
                "input_tokens": 3000, "output_tokens": 500, "total_tokens": 3500,
                "cost_usd": 0.04,
            },
        )
        events.append(e)
        t = e.end_time + 0.1

        # Retry: apply fix
        e = _make_event(
            EventType.TOOL_CALL, "Apply fix to src/auth/jwt.py", t, 0.15,
            tool_meta={"tool_name": "file_edit", "command": "apply_diff src/auth/jwt.py", "exit_code": 0},
        )
        events.append(e)
        t = e.end_time + 0.1

        # Retry: rerun tests
        e = _make_event(
            EventType.TOOL_CALL, "Rerun tests: pytest tests/auth/", t, 2.5 + random.random(),
            tool_meta={"tool_name": "bash", "command": "pytest tests/auth/ -v", "exit_code": 0},
        )
        events.append(e)
        t = e.end_time + 0.1

    # Step 8: Git commit (coordination)
    e = _make_event(
        EventType.COORDINATION, "Git commit", t, 0.3 + random.random() * 0.2,
    )
    events.append(e)

    trace = Trace(
        framework="aider",
        framework_version="0.52.0",
        task=task,
        events=events,
        success=success,
        config={"model": "gpt-4o", "edit_format": "diff"},
    )
    trace.compute_summary()
    return trace


def generate_sweagent_trace(
    task: str = "Fix django__django-11099",
    success: bool = True,
    seed: int | None = None,
) -> Trace:
    """
    Generate a realistic mock trace simulating SWE-agent's behavior.

    SWE-agent pattern: explore → locate → think → edit → test → iterate
    More exploration-heavy than Aider, with ACI-based file navigation.
    """
    if seed is not None:
        random.seed(seed)

    base_time = time.time() - 90
    t = base_time
    events: list[TraceEvent] = []

    # Step 1: Environment setup (coordination)
    e = _make_event(EventType.COORDINATION, "SWE-env: setup Docker container", t, 4.0 + random.random() * 2)
    events.append(e)
    t = e.end_time + 0.3

    # Step 2: Read issue / understand problem (LLM)
    e = _make_event(
        EventType.LLM_CALL, "Understand issue (Claude-3.5)", t, 2.5 + random.random(),
        llm_meta={
            "model": "claude-3.5-sonnet", "provider": "anthropic",
            "input_tokens": 1800, "output_tokens": 400, "total_tokens": 2200,
            "cost_usd": 0.015,
        },
    )
    events.append(e)
    understand_id = e.event_id
    t = e.end_time + 0.2

    # Steps 3-6: Exploration cycle (search, read files, think)
    search_commands = [
        "find_file 'models.py'",
        "search_dir 'class QuerySet'",
        "open django/db/models/query.py",
        "scroll_down",
        "goto 450",
    ]
    for cmd in search_commands:
        # LLM decides what to do
        e = _make_event(
            EventType.LLM_CALL, f"Think: plan next action", t, 1.5 + random.random() * 1.5,
            parent_id=understand_id,
            llm_meta={
                "model": "claude-3.5-sonnet", "provider": "anthropic",
                "input_tokens": 2000 + random.randint(0, 1500),
                "output_tokens": 150 + random.randint(0, 100),
                "total_tokens": 2150 + random.randint(0, 1600),
                "cost_usd": 0.012,
            },
        )
        events.append(e)
        think_id = e.event_id
        t = e.end_time + 0.1

        # Execute the command
        e = _make_event(
            EventType.TOOL_CALL, f"ACI: {cmd}", t, 0.3 + random.random() * 0.5,
            parent_id=think_id,
            tool_meta={"tool_name": "aci", "command": cmd, "exit_code": 0},
        )
        events.append(e)
        t = e.end_time + 0.15

    # Step 7: Edit the file
    e = _make_event(
        EventType.LLM_CALL, "Generate patch", t, 3.0 + random.random() * 2,
        llm_meta={
            "model": "claude-3.5-sonnet", "provider": "anthropic",
            "input_tokens": 3500, "output_tokens": 800, "total_tokens": 4300,
            "cost_usd": 0.03,
        },
    )
    events.append(e)
    patch_id = e.event_id
    t = e.end_time + 0.1

    e = _make_event(
        EventType.TOOL_CALL, "edit django/db/models/query.py", t, 0.2,
        parent_id=patch_id,
        tool_meta={"tool_name": "aci", "command": "edit 450:460", "exit_code": 0},
    )
    events.append(e)
    t = e.end_time + 0.1

    # Step 8: Run tests
    e = _make_event(
        EventType.TOOL_CALL, "Run tests: python -m pytest tests/", t, 5.0 + random.random() * 5,
        tool_meta={"tool_name": "bash", "command": "python -m pytest tests/queryset/", "exit_code": 0 if success else 1},
    )
    events.append(e)
    t = e.end_time + 0.2

    # Step 9: Submit
    e = _make_event(EventType.COORDINATION, "Submit patch", t, 0.5)
    events.append(e)

    trace = Trace(
        framework="swe-agent",
        framework_version="0.6.0",
        task=task,
        events=events,
        success=success,
        config={"model": "claude-3.5-sonnet", "aci": True},
    )
    trace.compute_summary()
    return trace


def generate_openhands_trace(
    task: str = "Create unit tests for payment module",
    success: bool = True,
    seed: int | None = None,
) -> Trace:
    """
    Generate a realistic mock trace simulating OpenHands behavior.

    OpenHands pattern: plan → delegate to agent → execute tools → iterate
    Has a heavier coordination/orchestration overhead.
    """
    if seed is not None:
        random.seed(seed)

    base_time = time.time() - 120
    t = base_time
    events: list[TraceEvent] = []

    # Step 1: Initialize workspace (coordination)
    e = _make_event(EventType.COORDINATION, "Initialize sandbox workspace", t, 6.0 + random.random() * 3)
    events.append(e)
    t = e.end_time + 0.5

    # Step 2: Planning phase
    e = _make_event(
        EventType.PLANNING, "Agent: create task plan", t, 4.0 + random.random() * 2,
        llm_meta={
            "model": "gpt-4o", "provider": "openai",
            "input_tokens": 2000, "output_tokens": 800, "total_tokens": 2800,
            "cost_usd": 0.028,
        },
    )
    events.append(e)
    plan_id = e.event_id
    t = e.end_time + 0.3

    # Step 3: Browse codebase
    browse_cmds = ["ls src/payment/", "cat src/payment/processor.py", "cat src/payment/models.py"]
    for cmd in browse_cmds:
        e = _make_event(
            EventType.TOOL_CALL, f"bash: {cmd}", t, 0.2 + random.random() * 0.3,
            parent_id=plan_id,
            tool_meta={"tool_name": "bash", "command": cmd, "exit_code": 0},
        )
        events.append(e)
        t = e.end_time + 0.1

    # Step 4: Generate tests via LLM
    e = _make_event(
        EventType.LLM_CALL, "Generate test code (GPT-4o)", t, 5.0 + random.random() * 3,
        parent_id=plan_id,
        llm_meta={
            "model": "gpt-4o", "provider": "openai",
            "input_tokens": 4000, "output_tokens": 1200, "total_tokens": 5200,
            "cost_usd": 0.052,
        },
    )
    events.append(e)
    gen_id = e.event_id
    t = e.end_time + 0.2

    # Step 5: Write test file
    e = _make_event(
        EventType.TOOL_CALL, "Write tests/test_payment.py", t, 0.3,
        parent_id=gen_id,
        tool_meta={"tool_name": "file_write", "command": "write tests/test_payment.py", "exit_code": 0},
    )
    events.append(e)
    t = e.end_time + 0.1

    # Step 6: Run tests (first attempt fails)
    e = _make_event(
        EventType.TOOL_CALL, "pytest tests/test_payment.py", t, 3.0 + random.random() * 2,
        tool_meta={"tool_name": "bash", "command": "pytest tests/test_payment.py -v", "exit_code": 1},
    )
    events.append(e)
    fail_id = e.event_id
    t = e.end_time + 0.2

    # Step 7: Retry - analyze and fix
    e = _make_event(
        EventType.RETRY, "Analyze test failures (GPT-4o)", t, 3.5 + random.random() * 2,
        parent_id=fail_id,
        llm_meta={
            "model": "gpt-4o", "provider": "openai",
            "input_tokens": 4500, "output_tokens": 600, "total_tokens": 5100,
            "cost_usd": 0.048,
        },
    )
    events.append(e)
    t = e.end_time + 0.1

    e = _make_event(
        EventType.TOOL_CALL, "Fix tests/test_payment.py", t, 0.2,
        tool_meta={"tool_name": "file_edit", "command": "edit tests/test_payment.py", "exit_code": 0},
    )
    events.append(e)
    t = e.end_time + 0.1

    # Step 8: Rerun tests
    e = _make_event(
        EventType.TOOL_CALL, "pytest tests/test_payment.py (retry)", t, 3.0 + random.random(),
        tool_meta={"tool_name": "bash", "command": "pytest tests/test_payment.py -v", "exit_code": 0},
    )
    events.append(e)
    t = e.end_time + 0.1

    # Step 9: Cleanup
    e = _make_event(EventType.COORDINATION, "Cleanup sandbox", t, 1.0)
    events.append(e)

    trace = Trace(
        framework="openhands",
        framework_version="0.15.0",
        task=task,
        events=events,
        success=success,
        config={"model": "gpt-4o", "sandbox": "docker"},
    )
    trace.compute_summary()
    return trace


def generate_sample_traces() -> list[Trace]:
    """Generate a full set of sample traces for all frameworks."""
    return [
        generate_aider_trace(seed=42),
        generate_aider_trace(task="Add pagination to API endpoints", seed=43),
        generate_sweagent_trace(seed=42),
        generate_sweagent_trace(task="Fix bug in URL routing", seed=43),
        generate_openhands_trace(seed=42),
        generate_openhands_trace(task="Implement rate limiting middleware", success=False, seed=43),
    ]
