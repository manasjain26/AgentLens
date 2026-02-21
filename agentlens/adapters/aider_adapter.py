"""
Aider Adapter

Instruments Aider's Coder class and LLM calls via litellm callbacks
to capture trace events. This is designed to work with Aider v0.50+.

Usage:
    from agentlens.adapters.aider_adapter import AiderAdapter

    adapter = AiderAdapter(task="Fix bug in auth module")
    adapter.instrument()
    # ... run aider ...
    trace = adapter.finalize(success=True)
"""

from __future__ import annotations

import functools
import time
from typing import Any, Optional

from agentlens.adapters import BaseAdapter
from agentlens.schema import EventType, LLMMetadata, ToolMetadata


class AiderAdapter(BaseAdapter):
    """Adapter for instrumenting Aider coding assistant."""

    framework_name = "aider"

    _original_send: Any = None
    _original_run_cmd: Any = None
    _patched: bool = False

    def instrument(self) -> None:
        """
        Monkey-patch Aider's core methods to capture trace events.

        Patches:
        1. litellm.completion — captures all LLM API calls
        2. Coder.run_cmd — captures tool (shell command) executions
        3. Coder.send — captures the high-level send-to-LLM cycle
        """
        if self._patched:
            return

        try:
            import litellm

            original_completion = litellm.completion
            adapter = self

            @functools.wraps(original_completion)
            def patched_completion(*args: Any, **kwargs: Any) -> Any:
                model = kwargs.get("model", args[0] if args else "unknown")
                messages = kwargs.get("messages", args[1] if len(args) > 1 else [])

                # Estimate input tokens from messages
                input_text = " ".join(
                    m.get("content", "") for m in messages if isinstance(m, dict)
                )
                estimated_input_tokens = len(input_text) // 4  # rough approximation

                event = adapter.start_event(
                    event_type=EventType.LLM_CALL,
                    name=f"LLM: {model}",
                    llm_metadata=LLMMetadata(
                        model=str(model),
                        provider="litellm",
                        input_tokens=estimated_input_tokens,
                        streaming=kwargs.get("stream", False),
                    ),
                )

                try:
                    result = original_completion(*args, **kwargs)

                    # Extract actual token usage from response
                    usage = getattr(result, "usage", None)
                    if usage and event.llm_metadata:
                        event.llm_metadata.input_tokens = getattr(usage, "prompt_tokens", 0)
                        event.llm_metadata.output_tokens = getattr(usage, "completion_tokens", 0)
                        event.llm_metadata.total_tokens = getattr(usage, "total_tokens", 0)

                    adapter.end_event(event)
                    return result

                except Exception as e:
                    event.type = EventType.ERROR
                    event.extra["error"] = str(e)
                    adapter.end_event(event)
                    raise

            litellm.completion = patched_completion
            self._original_send = original_completion

        except ImportError:
            pass  # litellm not installed, skip LLM instrumentation

        try:
            from aider.coders import Coder

            # Patch run_cmd for tool call tracking
            original_run = Coder.run_cmd
            adapter = self

            @functools.wraps(original_run)
            def patched_run_cmd(coder_self: Any, cmd: str, *args: Any, **kwargs: Any) -> Any:
                event = adapter.start_event(
                    event_type=EventType.TOOL_CALL,
                    name=f"cmd: {cmd[:50]}",
                    tool_metadata=ToolMetadata(
                        tool_name="shell",
                        command=cmd,
                    ),
                )
                try:
                    result = original_run(coder_self, cmd, *args, **kwargs)
                    if event.tool_metadata:
                        event.tool_metadata.exit_code = getattr(result, "returncode", 0)
                        event.tool_metadata.output_preview = str(result)[:200]
                    adapter.end_event(event)
                    return result
                except Exception as e:
                    event.type = EventType.ERROR
                    event.extra["error"] = str(e)
                    adapter.end_event(event)
                    raise

            Coder.run_cmd = patched_run_cmd
            self._original_run_cmd = original_run

        except ImportError:
            pass  # aider not installed

        self._patched = True

    def uninstrument(self) -> None:
        """Restore original methods."""
        if not self._patched:
            return

        try:
            import litellm
            if self._original_send:
                litellm.completion = self._original_send
        except ImportError:
            pass

        try:
            from aider.coders import Coder
            if self._original_run_cmd:
                Coder.run_cmd = self._original_run_cmd
        except ImportError:
            pass

        self._patched = False
