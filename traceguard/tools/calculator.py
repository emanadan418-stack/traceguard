"""Calculator tool – evaluates safe math expressions."""
from __future__ import annotations
import ast
import math
import operator
import re

from traceguard.tools.base import BaseTool, ToolDefinition, ToolResult, RiskLevel

# Allowed nodes in the AST
_SAFE_NODES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.FloorDiv, ast.USub, ast.UAdd, ast.Call, ast.Name,
    ast.Load,
}
# ast.Num was removed in Python 3.12; ast.Constant covers it in 3.8+

_SAFE_NAMES = {
    "abs": abs, "round": round, "min": min, "max": max,
    "sqrt": math.sqrt, "log": math.log, "log10": math.log10,
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "pi": math.pi, "e": math.e, "ceil": math.ceil, "floor": math.floor,
    "pow": math.pow, "exp": math.exp,
}


def _safe_eval(expr: str) -> float:
    """Evaluate a math expression safely using AST validation."""
    tree = ast.parse(expr.strip(), mode="eval")
    for node in ast.walk(tree):
        if type(node) not in _SAFE_NODES:
            raise ValueError(f"Unsafe operation: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in _SAFE_NAMES:
            raise ValueError(f"Unknown name: {node.id}")
    return eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}, _SAFE_NAMES)


class CalculatorTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="calculator",
            description=(
                "Evaluate a mathematical expression. Supports +, -, *, /, **, %, "
                "sqrt, log, sin, cos, tan, abs, round, min, max, pi, e."
            ),
            risk_level=RiskLevel.LOW,
            parameters={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Math expression to evaluate, e.g. '2 + 3 * sqrt(16)'",
                    }
                },
                "required": ["expression"],
            },
        )

    def execute(self, expression: str, **_) -> ToolResult:
        if not expression or not expression.strip():
            return ToolResult(success=False, output=None, error="Empty expression")
        try:
            result = _safe_eval(expression)
            return ToolResult(
                success=True,
                output=result,
                metadata={"expression": expression, "result_type": type(result).__name__},
            )
        except ZeroDivisionError:
            return ToolResult(success=False, output=None, error="Division by zero")
        except ValueError as e:
            return ToolResult(success=False, output=None, error=str(e))
        except Exception as e:
            return ToolResult(success=False, output=None, error=f"Evaluation error: {e}")
