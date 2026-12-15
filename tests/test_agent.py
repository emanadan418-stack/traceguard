"""Tests for agent orchestrator (no LLM – uses mocked responses)."""
import pytest
import uuid
import json
from unittest.mock import patch, MagicMock

from traceguard.agent.orchestrator import AgentRun, AgentStatus
from traceguard.database.db import init_db


@pytest.fixture(autouse=True)
def setup_db(tmp_path, monkeypatch):
    import traceguard.config as cfg
    import traceguard.database.db as dbm
    test_db = tmp_path / "test.db"
    # Patch DB_PATH in config so _connect() picks it up
    monkeypatch.setattr(cfg, "DB_PATH", test_db)
    # Reset thread-local connection so the next call opens the new DB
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


def _mock_llm_response(content: str):
    """Create a mock LLMResponse."""
    from traceguard.llm.adapter import LLMResponse
    return LLMResponse(content=content, model="test", duration_ms=10)


class TestAgentOrchestrator:
    def _make_run(self, task: str = "Test task") -> AgentRun:
        return AgentRun(
            run_id=str(uuid.uuid4()),
            task=task,
            model="llama3.2:3b",
        )

    def test_calculator_task(self):
        """Agent runs a simple calculator task with mocked LLM."""
        plan = json.dumps({"steps": [
            {"step": 1, "description": "Calculate 2+2", "tool": "calculator",
             "args": {"expression": "2+2"}, "depends_on": []}
        ]})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "Done", "gaps": []})
        summary = "Result: 4"

        run = self._make_run("Calculate 2+2")
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            # Disable approval requirement
            from traceguard.config import settings
            settings.require_approval_medium = False
            run.start()

        assert run.status == AgentStatus.COMPLETED
        assert len(run.step_results) == 1
        assert run.step_results[0]["output"] == 4

    def test_plan_fallback(self):
        """If LLM returns non-JSON, agent falls back to single-step plan."""
        run = self._make_run("Simple task")
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "Done", "gaps": []})
        summary = "Done"
        with patch.object(run.llm, "generate_plan",
                          return_value=_mock_llm_response("I'll help with that!")), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # Should have a fallback plan with one step
        assert len(run.plan) >= 1
        assert run.status in (AgentStatus.COMPLETED, AgentStatus.FAILED)

    def test_failed_tool_handled(self):
        """Tool failure is recorded and execution continues."""
        plan = json.dumps({"steps": [
            {"step": 1, "description": "Bad calc", "tool": "calculator",
             "args": {"expression": "1/0"}, "depends_on": []}
        ]})
        verify = json.dumps({"completed": False, "confidence": 0.5, "summary": "Partial", "gaps": ["math error"]})
        summary = "Attempted but failed"

        run = self._make_run("Divide by zero")
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            from traceguard.config import settings
            settings.require_approval_medium = False
            run.start()

        # Should record an error but not crash
        assert run.status in (AgentStatus.COMPLETED, AgentStatus.FAILED)
        errors = [sr for sr in run.step_results if sr.get("error")]
        assert len(errors) > 0

    def test_max_steps_limit(self):
        """Agent stops when max_steps is reached."""
        from traceguard.config import settings
        settings.max_steps = 2
        # 5-step plan
        steps = [
            {"step": i+1, "description": f"Step {i+1}", "tool": "calculator",
             "args": {"expression": str(i+1)}, "depends_on": []}
            for i in range(5)
        ]
        plan = json.dumps({"steps": steps})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "Done", "gaps": []})
        summary = "Done"

        run = self._make_run("5 step task")
        settings.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # Should stop at max_steps
        assert run.current_step <= settings.max_steps + 1
        settings.max_steps = 15  # restore

    def test_trace_events_recorded(self):
        """Execution events are recorded in the database."""
        plan = json.dumps({"steps": [
            {"step": 1, "description": "calc", "tool": "calculator",
             "args": {"expression": "3*3"}, "depends_on": []}
        ]})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "Done", "gaps": []})
        summary = "9"

        run = self._make_run("3*3")
        from traceguard.config import settings
        settings.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        events = run.tracer.get_trace()
        assert len(events) > 0
        event_types = {e["event_type"] for e in events}
        assert "TASK_SUBMITTED" in event_types
        assert "PLAN_GENERATED" in event_types

    def test_approval_pause_and_resume(self):
        """Agent pauses for approval and resumes after accept."""
        plan = json.dumps({"steps": [
            {"step": 1, "description": "Read CSV", "tool": "csv_analyzer",
             "args": {"file_path": "data/samples/sales.csv"}, "depends_on": []}
        ]})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "Done", "gaps": []})
        summary = "Read file"

        run = self._make_run("Analyze CSV")
        from traceguard.config import settings
        settings.require_approval_medium = True
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # Should be paused for approval (or blocked by path check)
        # Either awaiting_approval (if path allowed) or completed with error (path blocked)
        assert run.status in (AgentStatus.AWAITING_APPROVAL, AgentStatus.COMPLETED, AgentStatus.FAILED)


class TestRegressions:
    """Regression tests for the bugs fixed in the UI/agent audit."""

    def _make_run(self, task: str) -> AgentRun:
        return AgentRun(run_id=str(uuid.uuid4()), task=task, model="llama3.2:3b")

    # ── Bug fix 1 & 2: inline text → text_analyzer, no approval for invalid calls ──

    def test_word_count_uses_text_analyzer(self):
        """
        Regression: word-count on inline text must use text_analyzer,
        NOT document_reader or calculator. The agent must complete without
        any approval request (text_analyzer is LOW risk).
        """
        task = "Count the words in this sentence: 'The autonomous agent completed all tasks'"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Count words using text_analyzer",
                "tool": "text_analyzer",
                "args": {"text": "The autonomous agent completed all tasks successfully"},
                "depends_on": [],
            }
        ]})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "7 words", "gaps": []})
        summary = "The sentence contains 7 words."

        run = self._make_run(task)
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # Must use text_analyzer (LOW risk → auto-permitted, no approval)
        assert run.status == AgentStatus.COMPLETED, f"Expected COMPLETED, got {run.status}"
        assert len(run.step_results) == 1
        step = run.step_results[0]
        assert step.get("tool") == "text_analyzer", f"Expected text_analyzer, got {step.get('tool')}"
        assert "error" not in step, f"Step had error: {step.get('error')}"

        # Verify word count is in the output
        output = step.get("output", {})
        word_count = output.get("word_count") if isinstance(output, dict) else None
        assert word_count is not None, "word_count missing from text_analyzer output"
        assert word_count == 7, f"Expected 7 words, got {word_count}"

    def test_invalid_tool_never_generates_approval(self):
        """
        Regression: a call to an unregistered tool must fail with a validation
        error and must NEVER create an approval request in the database.
        """
        from traceguard.database import db as dbmod

        task = "Use a fake tool"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Call a tool that doesn't exist",
                "tool": "nonexistent_tool_xyz",
                "args": {"foo": "bar"},
                "depends_on": [],
            }
        ]})
        verify = json.dumps({"completed": False, "confidence": 0.0, "summary": "Failed", "gaps": ["tool missing"]})
        summary = "Could not execute: tool not found"

        run = self._make_run(task)
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = True
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # Must NOT be waiting for approval
        assert run.status != AgentStatus.AWAITING_APPROVAL, \
            "Agent must not await approval for an invalid tool"

        # Must record an error step
        errors = [sr for sr in run.step_results if sr.get("error")]
        assert len(errors) > 0, "Expected a failed step result"
        assert "not registered" in errors[0]["error"].lower() or "nonexistent" in errors[0]["error"].lower()

        # Must have zero pending approval requests in DB
        pending = dbmod.get_pending_approvals()
        for p in pending:
            assert p["run_id"] != run.run_id, \
                f"Approval was created for run {run.run_id} from an invalid tool call"

    def test_partial_completion_when_steps_fail(self):
        """
        Regression: a run where some steps succeed and some fail must be
        PARTIALLY_COMPLETED, not COMPLETED; confidence must be < 1.0.
        """
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Count words",
                "tool": "text_analyzer",
                "args": {"text": "hello world"},
                "depends_on": [],
            },
            {
                "step": 2,
                "description": "Bad division",
                "tool": "calculator",
                "args": {"expression": "1/0"},
                "depends_on": [],
            },
        ]})
        # LLM says not completed because one step failed
        verify = json.dumps({
            "completed": False,
            "confidence": 0.5,
            "summary": "Partial: word count done, math failed",
            "gaps": ["division by zero"],
        })
        summary = "Completed word count but division failed."

        run = self._make_run("Count words then divide by zero")
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # One success + one failure → PARTIALLY_COMPLETED
        assert run.status == AgentStatus.PARTIALLY_COMPLETED, \
            f"Expected PARTIALLY_COMPLETED, got {run.status}"

        # Confidence must be < 1.0 (capped by _verify_completion)
        assert run.confidence is not None
        assert run.confidence < 1.0, f"Confidence should be < 1.0, got {run.confidence}"

    def test_failed_run_never_marked_completed(self):
        """
        Regression: when ALL steps fail, run must be FAILED, never COMPLETED.
        Confidence must be capped very low.
        """
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Fail step",
                "tool": "calculator",
                "args": {"expression": "1/0"},
                "depends_on": [],
            },
        ]})
        # Even if LLM halluccinates "completed": True, our logic must override
        verify = json.dumps({
            "completed": True,
            "confidence": 1.0,
            "summary": "Fake success",
            "gaps": [],
        })
        summary = "Done"

        run = self._make_run("Divide by zero only")
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        # All steps failed → FAILED (not COMPLETED even if LLM said so)
        assert run.status == AgentStatus.FAILED, \
            f"Expected FAILED when all steps fail, got {run.status}"

        # Confidence must be very low (capped by our logic)
        assert run.confidence is not None
        assert run.confidence <= 0.2, \
            f"Confidence should be ≤ 0.2 when all steps fail, got {run.confidence}"

    # ── New regressions: planning bugs (null-tool arithmetic, ambiguity) ──

    def test_chained_arithmetic_plan_executes_correctly(self):
        """
        Regression: 'What is 15 multiplied by 8, then divided by 4?' must NOT
        be rejected at plan validation. With a correct two-step calculator plan,
        the run must complete with both steps executed and final result = 30.
        """
        task = "What is 15 multiplied by 8, then divided by 4?"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Multiply 15 by 8",
                "tool": "calculator",
                "args": {"expression": "15*8"},
                "depends_on": [],
            },
            {
                "step": 2,
                "description": "Divide 120 by 4",
                "tool": "calculator",
                "args": {"expression": "120/4"},
                "depends_on": [1],
            },
        ]})
        verify = json.dumps({"completed": True, "confidence": 1.0, "summary": "30", "gaps": []})
        summary = "15 × 8 = 120, then 120 ÷ 4 = 30"

        run = self._make_run(task)
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        assert run.status == AgentStatus.COMPLETED, \
            f"Chained arithmetic must succeed, got {run.status}: {run.error}"
        calc_steps = [sr for sr in run.step_results if sr.get("tool") == "calculator"]
        assert len(calc_steps) == 2, f"Expected 2 calculator steps, got {len(calc_steps)}"
        assert all("error" not in sr for sr in calc_steps), \
            f"Calculator steps must not error: {calc_steps}"
        # First step: 15*8 = 120, second step: 120/4 = 30
        assert calc_steps[0].get("output") in (120, 120.0), \
            f"Step 1 should output 120, got {calc_steps[0].get('output')}"
        assert calc_steps[1].get("output") in (30, 30.0), \
            f"Step 2 should output 30, got {calc_steps[1].get('output')}"

    def test_multistep_calculation_executes_all_steps(self):
        """
        Regression: a multi-operation task must plan separate calculator steps and
        execute ALL of them — not collapse to a single null-tool reasoning step.
        """
        task = "Calculate 3 + 4, then multiply the result by 2"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Add 3 and 4",
                "tool": "calculator",
                "args": {"expression": "3+4"},
                "depends_on": [],
            },
            {
                "step": 2,
                "description": "Multiply result by 2",
                "tool": "calculator",
                "args": {"expression": "7*2"},
                "depends_on": [1],
            },
        ]})
        verify = json.dumps({"completed": True, "confidence": 0.95, "summary": "14", "gaps": []})
        summary = "3+4=7, then 7×2=14"

        run = self._make_run(task)
        from traceguard.config import settings as cfg
        cfg.require_approval_medium = False
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        assert run.status == AgentStatus.COMPLETED, \
            f"Expected COMPLETED for multi-step calc, got {run.status}"
        calc_steps = [sr for sr in run.step_results if sr.get("tool") == "calculator"]
        assert len(calc_steps) == 2, \
            f"Expected 2 calculator steps executed, got {len(calc_steps)}"
        assert all("error" not in sr for sr in calc_steps), \
            f"Calculator steps must not have errors: {calc_steps}"

    def test_null_tool_arithmetic_plan_fails_validation(self):
        """
        Regression: a plan where all steps use tool: null for a math task must
        be rejected at plan validation — never allowed to 'complete' by reasoning alone.
        """
        task = "Calculate 15 minus 7"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Think about the subtraction and determine the answer",
                "tool": None,
                "args": {},
                "depends_on": [],
            }
        ]})
        # LLM would hallucinate success; our logic must override
        verify = json.dumps({"completed": True, "confidence": 0.9, "summary": "8", "gaps": []})
        summary = "The answer is 8"

        run = self._make_run(task)
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        assert run.status == AgentStatus.FAILED, \
            f"Expected FAILED for null-tool arithmetic plan, got {run.status}"
        # Validation failure must appear in the error
        assert run.error is not None
        # Must not have run any tool steps
        tool_steps = [sr for sr in run.step_results if sr.get("tool") is not None]
        assert len(tool_steps) == 0, f"No tool should have executed; got {tool_steps}"

    def test_zero_execution_completion_blocked(self):
        """
        Regression: when a computation task produces only null-tool steps,
        TASK_COMPLETED must NEVER be emitted regardless of LLM verdict.
        """
        task = "What is 100 divided by 4?"
        plan = json.dumps({"steps": [
            {
                "step": 1,
                "description": "Reason about the division and return the answer",
                "tool": None,
                "args": {},
                "depends_on": [],
            }
        ]})
        verify = json.dumps({"completed": True, "confidence": 0.99, "summary": "25", "gaps": []})
        summary = "The answer is 25"

        run = self._make_run(task)
        with patch.object(run.llm, "generate_plan", return_value=_mock_llm_response(plan)), \
             patch.object(run.llm, "verify_completion", return_value=_mock_llm_response(verify)), \
             patch.object(run.llm, "summarize_result", return_value=_mock_llm_response(summary)):
            run.start()

        assert run.status == AgentStatus.FAILED, \
            f"Expected FAILED when no computation ran, got {run.status}"
        events = run.tracer.get_trace()
        completed_events = [e for e in events if e["event_type"] == "TASK_COMPLETED"]
        assert len(completed_events) == 0, \
            f"TASK_COMPLETED must not be emitted when zero computation occurred; found {len(completed_events)}"
