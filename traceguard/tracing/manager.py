"""Trace manager – records every execution event for a run."""
from __future__ import annotations
import json
from datetime import datetime
from typing import Any

from traceguard.database import db


class TraceManager:
    """
    Records an ordered, timestamped sequence of events for one agent run.
    Every significant state transition is recorded here.
    """

    # Event type constants
    TASK_SUBMITTED = "TASK_SUBMITTED"
    PLAN_GENERATED = "PLAN_GENERATED"
    PLAN_VALIDATED = "PLAN_VALIDATED"
    STEP_STARTED = "STEP_STARTED"
    TOOL_SELECTED = "TOOL_SELECTED"
    POLICY_EVALUATED = "POLICY_EVALUATED"
    APPROVAL_REQUESTED = "APPROVAL_REQUESTED"
    APPROVAL_RECEIVED = "APPROVAL_RECEIVED"
    TOOL_EXECUTING = "TOOL_EXECUTING"
    TOOL_COMPLETED = "TOOL_COMPLETED"
    TOOL_FAILED = "TOOL_FAILED"
    STEP_COMPLETED = "STEP_COMPLETED"
    STEP_FAILED = "STEP_FAILED"
    REPLANNING = "REPLANNING"
    RETRY = "RETRY"
    COMPLETION_CHECK = "COMPLETION_CHECK"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"
    AGENT_DECISION = "AGENT_DECISION"

    def __init__(self, run_id: str):
        self.run_id = run_id
        self._seq = 0

    def record(self, event_type: str, data: dict) -> None:
        self._seq += 1
        db.append_event(self.run_id, self._seq, event_type, data)

    def get_trace(self) -> list[dict]:
        return db.get_trace(self.run_id)

    @staticmethod
    def export_json(run_id: str) -> str:
        """Export the full trace as a JSON string."""
        run = db.get_run(run_id)
        events = db.get_trace(run_id)
        approvals = db.get_approvals_for_run(run_id)
        return json.dumps(
            {"run": run, "events": events, "approvals": approvals},
            indent=2,
            default=str,
        )

    @staticmethod
    def event_summary(events: list[dict]) -> dict:
        """Aggregate counts of event types."""
        counts: dict[str, int] = {}
        for ev in events:
            et = ev["event_type"]
            counts[et] = counts.get(et, 0) + 1
        return counts
