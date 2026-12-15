"""Tool registry – single source of truth for all registered tools."""
from __future__ import annotations
from typing import TYPE_CHECKING

from traceguard.tools.base import BaseTool, RiskLevel
from traceguard.tools.calculator import CalculatorTool
from traceguard.tools.text_analyzer import TextAnalyzerTool
from traceguard.tools.json_validator import JSONValidatorTool
from traceguard.tools.csv_analyzer import CSVAnalyzerTool
from traceguard.tools.document_reader import DocumentReaderTool
from traceguard.tools.dataset_search import DatasetSearchTool


class ToolRegistry:
    """Central registry – tools are registered once at startup."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
        self._register_defaults()

    def _register_defaults(self):
        for tool in [
            CalculatorTool(),
            TextAnalyzerTool(),
            JSONValidatorTool(),
            CSVAnalyzerTool(),
            DocumentReaderTool(),
            DatasetSearchTool(),
        ]:
            self._tools[tool.name] = tool

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def all_tools(self) -> list[BaseTool]:
        return list(self._tools.values())

    def all_definitions(self) -> list[dict]:
        return [t.definition.to_dict() for t in self._tools.values()]

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def __contains__(self, name: str) -> bool:
        return name in self._tools


# Singleton
_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry
