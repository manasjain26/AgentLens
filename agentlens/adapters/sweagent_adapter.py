"""
SWE-agent Adapter

Instruments SWE-agent's Agent class and SWEEnv to capture trace events.
Hooks into Agent.forward(), SWEEnv command execution, and history processing.

Usage:
    from agentlens.adapters.sweagent_adapter import SWEAgentAdapter

    adapter = SWEAgentAdapter(task="Fix django__django-11099")
    adapter.instrument()
    # ... run swe-agent ...
    trace = adapter.finalize(success=True)
"""

from __future__ import annotations

import functools
import time
from typing import Any, Optional

from agentlens.adapters import BaseAdapter
from agentlens.schema import EventType, LLMMetadata, ToolMetadata


class SWEAgentAdapter(BaseAdapter):
    """Adapter for instrumenting SWE-agent."""

    framework_name = "swe-agent"

    _original_forward: Any = None
    _original_execute: Any = None
    _patched: bool = False

    def instrument(self) -> None:
        """
        Monkey-patch SWE-agent's core methods.

        Patches:
        1. Agent.forward() — captures the main LLM reasoning loop
        2. SWEEnv command execution — captures tool/command calls
        """
        if self._patched:
            return

        adapter = self

        try:
            from sweagent.agent.agent import Agent

            original_forward = Agent.forward
            self._original_forward = original_forward

            @functools.wraps(original_forward)
            def patched_forward(agent_self: Any, *args: Any, **kwargs: Any) -> Any:
                event = adapter.start_event(
                    event_type=EventType.LLM_CALL,
                    name="SWE-agent: forward (LLM reasoning)",
                    llm_metadata=LLMMetadata(
                        model=getattr(agent_self, "model_name", "unknown"),
                        provider="sweagent",
                    ),
                )
                try:
                    result = original_forward(agent_self, *args, **kwargs)
                    adapter.end_event(event)
                    return result
                except Exception as e:
                    event.type = EventType.ERROR
                    event.extra["error"] = str(e)
                    adapter.end_event(event)
                    raise

            Agent.forward = patched_forward

        except ImportError:
            pass

        try:
            from sweagent.environment.swe_env import SWEEnv

            # Look for the method that executes commands
            execute_method_name = None
            for name in ["communicate", "execute", "run_command"]:
                if hasattr(SWEEnv, name):
                    execute_method_name = name
                    break

            if execute_method_name:
                original_execute = getattr(SWEEnv, execute_method_name)
                self._original_execute = (execute_method_name, original_execute)

                @functools.wraps(original_execute)
                def patched_execute(env_self: Any, cmd: str, *args: Any, **kwargs: Any) -> Any:
                    event = adapter.start_event(
                        event_type=EventType.TOOL_CALL,
                        name=f"env: {cmd[:50]}",
                        tool_metadata=ToolMetadata(
                            tool_name="swe_env",
                            command=cmd,
                        ),
                    )
                    try:
                        result = original_execute(env_self, cmd, *args, **kwargs)
                        if event.tool_metadata:
                            event.tool_metadata.output_preview = str(result)[:200]
                        adapter.end_event(event)
                        return result
                    except Exception as e:
                        event.type = EventType.ERROR
                        event.extra["error"] = str(e)
                        adapter.end_event(event)
                        raise

                setattr(SWEEnv, execute_method_name, patched_execute)

        except ImportError:
            pass

        self._patched = True

    def uninstrument(self) -> None:
        """Restore original methods."""
        if not self._patched:
            return

        try:
            from sweagent.agent.agent import Agent
            if self._original_forward:
                Agent.forward = self._original_forward
        except ImportError:
            pass

        try:
            from sweagent.environment.swe_env import SWEEnv
            if self._original_execute:
                method_name, original = self._original_execute
                setattr(SWEEnv, method_name, original)
        except ImportError:
            pass

        self._patched = False
