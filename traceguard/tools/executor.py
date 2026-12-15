"""Tool executor – validates args and runs tools through the controlled layer."""
from __future__ import annotations
import signal
import threading
import time
from typing import Any

from traceguard.tools.base import ToolResult
from traceguard.tools.registry import get_registry
from traceguard.config import settings


class ToolExecutionError(Exception):
    pass


def _run_with_timeout(tool, kwargs: dict, timeout: int) -> ToolResult:
    """Run a tool with a wall-clock timeout using a thread."""
    result_holder: list[ToolResult | Exception] = []

    def target():
        try:
            result_holder.append(tool.execute(**kwargs))
        except Exception as e:
            result_holder.append(e)

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout=timeout)
    if t.is_alive():
        return ToolResult(success=False, output=None, error=f"Tool timed out after {timeout}s")
    if not result_holder:
        return ToolResult(success=False, output=None, error="Tool returned no result")
    res = result_holder[0]
    if isinstance(res, Exception):
        return ToolResult(success=False, output=None, error=str(res))
    return res


def _validate_args(tool_name: str, args: dict) -> tuple[bool, str]:
    """Basic arg validation against the tool's parameter schema."""
    registry = get_registry()
    tool = registry.get(tool_name)
    if not tool:
        return False, f"Unknown tool: {tool_name}"
    schema = tool.definition.parameters
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    for key in required:
        if key not in args:
            return False, f"Missing required argument '{key}' for tool '{tool_name}'"
    # Type check where possible
    for key, val in args.items():
        if key in properties:
            expected_type = properties[key].get("type")
            if expected_type == "string" and not isinstance(val, str):
                args[key] = str(val)  # coerce
            elif expected_type == "integer" and isinstance(val, float):
                args[key] = int(val)  # coerce float→int
    return True, ""


class ToolExecutor:
    """The only component that may call tool.execute()."""

    def __init__(self, timeout: int | None = None):
        self.timeout = timeout or settings.step_timeout

    def validate_only(self, tool_name: str, args: dict) -> tuple[bool, str]:
        """Pre-validate a call without executing or touching the policy engine."""
        registry = get_registry()
        if tool_name not in registry:
            return False, f"Tool '{tool_name}' is not registered. Allowed: {registry.names()}"
        return _validate_args(tool_name, args)

    def run(self, tool_name: str, args: dict) -> ToolResult:
        registry = get_registry()

        # 1. Tool must be registered
        if tool_name not in registry:
            return ToolResult(
                success=False, output=None, retryable=False,
                error=f"Tool '{tool_name}' is not registered. Allowed: {registry.names()}"
            )

        # 2. Validate args – non-retryable: same args will produce same error
        ok, err = _validate_args(tool_name, args)
        if not ok:
            return ToolResult(success=False, output=None, error=err, retryable=False)

        # 3. Execute with timeout – execution failures may be retryable
        tool = registry.get(tool_name)
        try:
            return _run_with_timeout(tool, args, self.timeout)
        except Exception as e:
            return ToolResult(success=False, output=None, error=f"Executor error: {e}")
