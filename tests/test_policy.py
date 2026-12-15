"""Tests for the policy engine."""
import pytest
import uuid
from unittest.mock import patch

from traceguard.policy.engine import PolicyEngine
from traceguard.tools.base import RiskLevel
from traceguard.database.db import init_db


@pytest.fixture(autouse=True)
def setup_db(tmp_path, monkeypatch):
    """Use a temporary database for each test."""
    import traceguard.config as cfg
    import traceguard.database.db as dbm
    test_db = tmp_path / "test.db"
    monkeypatch.setattr(cfg, "DB_PATH", test_db)
    if hasattr(dbm._local, "conn") and dbm._local.conn:
        try:
            dbm._local.conn.close()
        except Exception:
            pass
        dbm._local.conn = None
    init_db()
    yield
    if hasattr(dbm._local, "conn") and dbm._local.conn:
        try:
            dbm._local.conn.close()
        except Exception:
            pass
        dbm._local.conn = None


class TestPolicyEngine:
    def setup_method(self):
        self.engine = PolicyEngine()
        self.run_id = str(uuid.uuid4())
        # Insert a stub run so FK on approval_requests passes
        from traceguard.database.db import save_run
        from datetime import datetime, timezone
        save_run({
            "id": self.run_id,
            "task": "test task",
            "model": "test",
            "status": "executing",
            "result": None,
            "error": None,
            "steps_taken": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
            "duration_s": None,
        })

    def test_low_risk_permitted(self):
        d = self.engine.evaluate(self.run_id, "calculator", {"expression": "2+2"})
        assert d.allowed is True
        assert d.risk_level == RiskLevel.LOW
        assert d.requires_approval is False

    def test_unregistered_tool_blocked(self):
        d = self.engine.evaluate(self.run_id, "shell_exec", {"cmd": "dir"})
        assert d.allowed is False
        assert d.risk_level == RiskLevel.HIGH

    def test_path_traversal_blocked(self):
        d = self.engine.evaluate(self.run_id, "document_reader", {"file_path": "../../etc/passwd"})
        assert d.allowed is False
        assert d.risk_level == RiskLevel.HIGH

    def test_out_of_bounds_path_blocked(self):
        d = self.engine.evaluate(self.run_id, "csv_analyzer",
                                  {"file_path": "C:/Windows/System32/something.csv"})
        assert d.allowed is False

    def test_medium_risk_requires_approval(self):
        from traceguard.config import settings
        settings.require_approval_medium = True
        from traceguard.config import SAMPLES_DIR
        path = str(SAMPLES_DIR / "sales.csv")
        d = self.engine.evaluate(self.run_id, "csv_analyzer", {"file_path": path})
        assert d.requires_approval is True
        assert d.approval_id is not None

    def test_medium_risk_auto_permitted(self):
        from traceguard.config import settings
        settings.require_approval_medium = False
        from traceguard.config import SAMPLES_DIR
        path = str(SAMPLES_DIR / "sales.csv")
        d = self.engine.evaluate(self.run_id, "csv_analyzer", {"file_path": path})
        assert d.allowed is True
        assert d.requires_approval is False
        settings.require_approval_medium = True

    def test_approval_decision_approved(self):
        from traceguard.config import settings, SAMPLES_DIR
        settings.require_approval_medium = True
        path = str(SAMPLES_DIR / "sales.csv")
        d = self.engine.evaluate(self.run_id, "csv_analyzer", {"file_path": path})
        assert d.approval_id
        self.engine.record_approval_decision(d.approval_id, True)
        status = self.engine.check_approval_status(d.approval_id)
        assert status == "approved"

    def test_approval_decision_rejected(self):
        from traceguard.config import settings, SAMPLES_DIR
        settings.require_approval_medium = True
        path = str(SAMPLES_DIR / "sales.csv")
        d = self.engine.evaluate(self.run_id, "csv_analyzer", {"file_path": path})
        self.engine.record_approval_decision(d.approval_id, False)
        status = self.engine.check_approval_status(d.approval_id)
        assert status == "rejected"
