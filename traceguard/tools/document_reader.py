"""Document reader tool – reads text files safely."""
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


SAFE_EXTENSIONS = {".txt", ".md", ".json", ".csv", ".tsv", ".log", ".rst", ".yaml", ".yml"}


class DocumentReaderTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="document_reader",
            description=(
                "Read a text file and return its content. "
                "Supported: .txt, .md, .json, .csv, .log, .yaml. "
                "Restricted to the data/samples directory."
            ),
            risk_level=RiskLevel.MEDIUM,
            parameters={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the text file to read.",
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters to return (default 10000).",
                        "default": 10000,
                    },
                    "encoding": {
                        "type": "string",
                        "description": "File encoding (default utf-8).",
                        "default": "utf-8",
                    },
                },
                "required": ["file_path"],
            },
        )

    def execute(self, file_path: str, max_chars: int = 10000, encoding: str = "utf-8", **_) -> ToolResult:
        if not file_path:
            return ToolResult(success=False, output=None, error="file_path is required")
        if not _is_allowed_path(file_path):
            return ToolResult(
                success=False, output=None,
                error=f"Access denied – path not in allowed directories: {file_path}"
            )
        p = Path(file_path)
        if not p.exists():
            return ToolResult(success=False, output=None, error=f"File not found: {file_path}")
        if p.suffix.lower() not in SAFE_EXTENSIONS:
            return ToolResult(
                success=False, output=None,
                error=f"Unsupported file type: {p.suffix}. Allowed: {', '.join(SAFE_EXTENSIONS)}"
            )
        try:
            content = p.read_text(encoding=encoding, errors="replace")
            truncated = False
            if len(content) > max_chars:
                content = content[:max_chars]
                truncated = True
            return ToolResult(
                success=True,
                output={
                    "file_path": str(p),
                    "content": content,
                    "char_count": len(content),
                    "truncated": truncated,
                    "line_count": content.count("\n") + 1,
                },
                metadata={
                    "file_size_bytes": p.stat().st_size,
                    "extension": p.suffix,
                },
            )
        except UnicodeDecodeError:
            return ToolResult(
                success=False, output=None,
                error=f"Cannot decode file with encoding '{encoding}'. Try encoding='latin-1'."
            )
        except Exception as e:
            return ToolResult(success=False, output=None, error=str(e))
