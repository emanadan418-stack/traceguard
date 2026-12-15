"""CSV analyzer tool – reads and summarizes CSV files."""
from __future__ import annotations
from pathlib import Path

from traceguard.tools.base import BaseTool, ToolDefinition, ToolResult, RiskLevel
from traceguard.config import settings


def _is_allowed_path(path_str: str) -> bool:
    p = Path(path_str).resolve()
    for allowed in settings.allowed_read_dirs:
        if str(p).startswith(str(Path(allowed).resolve())):
            return True
    return False


class CSVAnalyzerTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="csv_analyzer",
            description=(
                "Read and analyze a CSV file: row/column counts, column names, "
                "data types, missing values, numeric statistics, and a sample."
            ),
            risk_level=RiskLevel.MEDIUM,
            parameters={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Absolute or relative path to the CSV file.",
                    },
                    "max_rows": {
                        "type": "integer",
                        "description": "Maximum rows to analyze (default 1000).",
                        "default": 1000,
                    },
                },
                "required": ["file_path"],
            },
        )

    def execute(self, file_path: str, max_rows: int = 1000, **_) -> ToolResult:
        import csv, io

        if not file_path:
            return ToolResult(success=False, output=None, error="file_path is required")
        if not _is_allowed_path(file_path):
            return ToolResult(
                success=False, output=None,
                error=f"Path not in allowed directories: {file_path}"
            )
        p = Path(file_path)
        if not p.exists():
            return ToolResult(success=False, output=None, error=f"File not found: {file_path}")
        if p.suffix.lower() not in {".csv", ".tsv", ".txt"}:
            return ToolResult(success=False, output=None, error="File must be .csv, .tsv, or .txt")

        try:
            with open(p, newline="", encoding="utf-8-sig", errors="replace") as f:
                # Sniff dialect
                sample = f.read(2048)
                f.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample)
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(f, dialect=dialect)
                columns = reader.fieldnames or []
                rows = []
                for i, row in enumerate(reader):
                    if i >= max_rows:
                        break
                    rows.append(dict(row))

            if not rows:
                return ToolResult(success=True, output={"row_count": 0, "columns": columns, "sample": []})

            row_count = len(rows)
            # Stats per column
            col_stats = {}
            for col in columns:
                values = [r.get(col, "") for r in rows]
                non_empty = [v for v in values if v and v.strip()]
                missing = row_count - len(non_empty)
                # Try numeric
                nums = []
                for v in non_empty:
                    try:
                        nums.append(float(v))
                    except (ValueError, TypeError):
                        pass
                if nums:
                    col_stats[col] = {
                        "type": "numeric",
                        "missing": missing,
                        "min": round(min(nums), 4),
                        "max": round(max(nums), 4),
                        "mean": round(sum(nums) / len(nums), 4),
                        "count": len(nums),
                    }
                else:
                    unique = len(set(non_empty))
                    col_stats[col] = {
                        "type": "text",
                        "missing": missing,
                        "unique_values": unique,
                        "sample_values": list(set(non_empty))[:5],
                    }

            return ToolResult(
                success=True,
                output={
                    "file_path": str(p),
                    "row_count": row_count,
                    "column_count": len(columns),
                    "columns": columns,
                    "column_stats": col_stats,
                    "sample": rows[:5],
                },
                metadata={"file_size_bytes": p.stat().st_size},
            )
        except Exception as e:
            return ToolResult(success=False, output=None, error=str(e))
