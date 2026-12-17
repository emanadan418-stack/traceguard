"""Central configuration for TraceGuard."""
from __future__ import annotations
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
SAMPLES_DIR = DATA_DIR / "samples"

DATA_DIR.mkdir(exist_ok=True)
SAMPLES_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    # Ollama
    ollama_host: str = Field(default="http://localhost:11434")
    default_model: str = Field(default="llama3.2:3b")
    llm_timeout: int = Field(default=120)

    # Agent
    max_steps: int = Field(default=15)
    max_retries: int = Field(default=3)
    step_timeout: int = Field(default=60)

    # Policy
    require_approval_medium: bool = Field(default=True)
    block_high_risk: bool = Field(default=True)

    # Files – paths allowed for file-reading tools
    allowed_read_dirs: list[str] = Field(default_factory=lambda: [
        str(SAMPLES_DIR),
        str(DATA_DIR),
    ])

    # Database – configurable so self-hosted deployments can use a volume mount
    database_path: str = Field(default_factory=lambda: str(DATA_DIR / "traceguard.db"))

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()

# DB_PATH is computed after settings so DATABASE_PATH env var is respected.
# db.py imports this at call time, so tests can still monkeypatch it directly.
DB_PATH = Path(settings.database_path)
DB_PATH.parent.mkdir(exist_ok=True)
