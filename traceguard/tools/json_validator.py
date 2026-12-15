"""JSON validator tool – validates and analyzes JSON."""
from __future__ import annotations
import json
from typing import Any

from traceguard.tools.base import BaseTool, ToolDefinition, ToolResult, RiskLevel


def _describe_json(obj: Any, depth: int = 0) -> dict:
    """Recursively describe a JSON structure."""
    if isinstance(obj, dict):
        return {
            "type": "object",
            "keys": list(obj.keys()),
            "key_count": len(obj),
            "nested": {k: _describe_json(v, depth + 1) for k, v in list(obj.items())[:10]}
            if depth < 2 else {},
        }
    elif isinstance(obj, list):
        item_types = list({type(i).__name__ for i in obj[:20]})
        return {
            "type": "array",
            "length": len(obj),
            "item_types": item_types,
            "sample": obj[:3] if depth < 2 else [],
        }
    else:
        return {"type": type(obj).__name__, "value": str(obj)[:100]}


class JSONValidatorTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="json_validator",
            description=(
                "Validate a JSON string and describe its structure: "
                "type, keys, nesting depth, and value types."
            ),
            risk_level=RiskLevel.LOW,
            parameters={
                "type": "object",
                "properties": {
                    "json_string": {
                        "type": "string",
                        "description": "The JSON string to validate.",
                    }
                },
                "required": ["json_string"],
            },
        )

    def execute(self, json_string: str, **_) -> ToolResult:
        if not json_string or not json_string.strip():
            return ToolResult(success=False, output=None, error="Empty input")
        try:
            parsed = json.loads(json_string)
        except json.JSONDecodeError as e:
            # Return success=True; the tool ran correctly and determined JSON is invalid
            return ToolResult(
                success=True,
                output={"valid": False, "error": str(e), "position": e.pos},
            )
        try:
            structure = _describe_json(parsed)
            # Compute depth
            def max_depth(obj, d=0):
                if isinstance(obj, dict):
                    return max((max_depth(v, d + 1) for v in obj.values()), default=d)
                if isinstance(obj, list):
                    return max((max_depth(i, d + 1) for i in obj), default=d)
                return d

            depth = max_depth(parsed)
            size_bytes = len(json_string.encode())
            return ToolResult(
                success=True,
                output={
                    "valid": True,
                    "structure": structure,
                    "max_depth": depth,
                    "size_bytes": size_bytes,
                    "root_type": type(parsed).__name__,
                },
            )
        except Exception as e:
            return ToolResult(success=False, output=None, error=f"Analysis error: {e}")
