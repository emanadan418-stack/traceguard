"""Dataset search tool – searches through local CSV/text datasets."""
from __future__ import annotations
import csv
import re
from pathlib import Path

from traceguard.tools.base import BaseTool, ToolDefinition, ToolResult, RiskLevel
from traceguard.config import settings, SAMPLES_DIR


def _is_allowed_path(path_str: str) -> bool:
    p = Path(path_str).resolve()
    for allowed in settings.allowed_read_dirs:
        if str(p).startswith(str(Path(allowed).resolve())):
            return True
    return False


class DatasetSearchTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="dataset_search",
            description=(
                "Search a local CSV dataset for rows matching a query string. "
                "Optionally filter by column name. Returns matching rows."
            ),
            risk_level=RiskLevel.MEDIUM,
            parameters={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the CSV file to search.",
                    },
                    "query": {
                        "type": "string",
                        "description": "Text to search for (case-insensitive).",
                    },
                    "column": {
                        "type": "string",
                        "description": "Specific column to search in. If omitted, searches all columns.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of matching rows to return (default 20).",
                        "default": 20,
                    },
                },
                "required": ["file_path", "query"],
            },
        )

    def execute(
        self,
        file_path: str,
        query: str,
        column: str | None = None,
        max_results: int = 20,
        **_,
    ) -> ToolResult:
        if not file_path:
            return ToolResult(success=False, output=None, error="file_path is required")
        if not query:
            return ToolResult(success=False, output=None, error="query is required")
        if not _is_allowed_path(file_path):
            return ToolResult(
                success=False, output=None,
                error=f"Access denied: {file_path}"
            )
        p = Path(file_path)
        if not p.exists():
            return ToolResult(success=False, output=None, error=f"File not found: {file_path}")
        try:
            pattern = re.compile(re.escape(query), re.IGNORECASE)
            matches = []
            total_scanned = 0
            with open(p, newline="", encoding="utf-8-sig", errors="replace") as f:
                reader = csv.DictReader(f)
                columns = reader.fieldnames or []
                for row in reader:
                    total_scanned += 1
                    if column:
                        val = row.get(column, "")
                        hit = bool(pattern.search(str(val)))
                    else:
                        hit = any(pattern.search(str(v)) for v in row.values())
                    if hit:
                        matches.append(dict(row))
                        if len(matches) >= max_results:
                            break
            return ToolResult(
                success=True,
                output={
                    "query": query,
                    "column_filter": column,
                    "matches_found": len(matches),
                    "total_scanned": total_scanned,
                    "results": matches,
                    "columns": columns,
                },
            )
        except Exception as e:
            return ToolResult(success=False, output=None, error=str(e))

    def list_available_datasets(self) -> list[str]:
        """Return names of CSV files in the samples directory."""
        return [f.name for f in SAMPLES_DIR.glob("*.csv")]
