"""Base classes for all TraceGuard tools."""
from __future__ import annotations
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

from pydantic import BaseModel, field_validator


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ToolResult(BaseModel):
    success: bool
    output: Any
    error: str | None = None
    metadata: dict = {}
    retryable: bool = True  # False for validation/arg errors – don't retry those

    @property
    def as_dict(self) -> dict:
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "metadata": self.metadata,
        }


class ToolDefinition(BaseModel):
    name: str
    description: str
    risk_level: RiskLevel
    parameters: dict  # JSON Schema for args

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "risk_level": self.risk_level.value,
            "parameters": self.parameters,
        }


class BaseTool(ABC):
    """All registered tools must extend this class."""

    @property
    @abstractmethod
    def definition(self) -> ToolDefinition:
        ...

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        ...

    @property
    def name(self) -> str:
        return self.definition.name

    @property
    def risk_level(self) -> RiskLevel:
        return self.definition.risk_level
