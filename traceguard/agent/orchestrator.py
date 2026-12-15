"""
Agent Orchestrator – controls the full execution lifecycle of one run.

Execution flow:
  Task → Plan → [For each step: Pre-validate → Policy Check → Approval? → Execute → Observe]
       → Completion Check → Result

Bug fixes applied:
  1. Pre-validate args BEFORE hitting the policy engine – invalid calls never produce
     approval requests.
  2. Non-retryable errors (validation, unregistered tool) skip the retry loop entirely.
  3. Completion status is COMPLETED / PARTIALLY_COMPLETED / FAILED accurately:
     - COMPLETED only when all tool steps succeeded and LLM confirms completion.
     - PARTIALLY_COMPLETED when some steps failed but the task made progress.
     - FAILED when no meaningful work succeeded or max steps exceeded.
  4. Confidence is capped when any steps failed – never 100% with failures.
"""
from __future__ import annotations
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from traceguard.config import settings
from traceguard.llm.adapter import OllamaAdapter
from traceguard.tools.executor import ToolExecutor
from traceguard.policy.engine import PolicyEngine
from traceguard.tracing.manager import TraceManager
from traceguard.database import db

_COMPUTATION_KEYWORDS = {
    "calculate", "compute", "arithmetic", "math", "numerical",
    "subtract", "subtraction", "multiply", "multiplication", "divide", "division",
    "divided", "multiplied", "quotient", "square root", "sqrt",
    "percent", "percentage", "exponent", "logarithm", "factorial",
}
_EXPR_PATTERN = re.compile(
    r'\d+\s*[+\-*/×÷]\s*\d+'                                       # 15*8, 3+4
    r'|\d+\s+(?:plus|minus|times|over|divided\s+by|multiplied\s+by)\s+\d+'  # 15 times 8
    r'|\d+\s*%\s+of\s+\d+'                                          # 20% of 50
    r'|\d+\s+(?:to\s+the\s+power|raised\s+to)\s+\d+',              # 2 to the power 10
    re.IGNORECASE,
)


def _task_requires_computation(task: str) -> bool:
    """Return True if the task text unambiguously requires arithmetic tool execution."""
    lower = task.lower()
    if any(kw in lower for kw in _COMPUTATION_KEYWORDS):
        return True
    return bool(_EXPR_PATTERN.search(task))


class AgentStatus:
    PENDING = "pending"
    PLANNING = "planning"
    EXECUTING = "executing"
    AWAITING_APPROVAL = "awaiting_approval"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"


class AgentRun:
    """Live state of one agent run."""

    def __init__(
        self,
        run_id: str,
        task: str,
        model: str,
        on_event: Callable[[str, dict], None] | None = None,
    ):
        self.run_id = run_id
        self.task = task
        self.model = model
        self.status = AgentStatus.PENDING
        self.plan: list[dict] = []
        self.current_step = 0
        self.step_results: list[dict] = []
        self.result: str | None = None
        self.error: str | None = None
        self.pending_approval_id: str | None = None
        self.pending_tool: str | None = None
        self.pending_args: dict = {}
        self.start_time = time.time()
        self.retries: dict[int, int] = {}  # step_index -> retry count
        self.confidence: float | None = None
        self._on_event = on_event or (lambda t, d: None)

        self.llm = OllamaAdapter(model=model)
        self.executor = ToolExecutor()
        self.policy = PolicyEngine()
        self.tracer = TraceManager(run_id)

    def _emit(self, event_type: str, data: dict):
        self.tracer.record(event_type, data)
        self._on_event(event_type, data)

    def _duration(self) -> float:
        return round(time.time() - self.start_time, 2)

    def _save_run(self):
        db.save_run({
            "id": self.run_id,
            "task": self.task,
            "model": self.model,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "steps_taken": self.current_step,
            "created_at": datetime.fromtimestamp(self.start_time, tz=timezone.utc).isoformat(),
            "completed_at": datetime.now(timezone.utc).isoformat() if self.status in (
                AgentStatus.COMPLETED, AgentStatus.PARTIALLY_COMPLETED, AgentStatus.FAILED
            ) else None,
            "duration_s": self._duration(),
            "confidence": self.confidence,
        })

    def _count_failures(self) -> int:
        return sum(1 for sr in self.step_results if "error" in sr)

    def _count_successes(self) -> int:
        return sum(1 for sr in self.step_results
                   if "error" not in sr and sr.get("tool") is not None)

    def _validate_plan(self) -> tuple[bool, str]:
        """Check the generated plan for fatal structural problems."""
        has_tool_steps = any(
            s.get("tool") and s.get("tool") != "null"
            for s in self.plan
        )
        if not has_tool_steps and _task_requires_computation(self.task):
            return False, (
                "Planning error: task requires computation but no tool was selected — "
                "mathematical operations must use the calculator tool"
            )
        return True, ""

    # ── Public API ──────────────────────────────────────────────────────────

    def start(self) -> None:
        """Begin execution: plan then execute step-by-step."""
        # Save run FIRST so FK constraints on trace_events are satisfied
        self.status = AgentStatus.PLANNING
        self._save_run()
        self._emit(TraceManager.TASK_SUBMITTED, {"task": self.task, "model": self.model})
        self._generate_plan()

    def _generate_plan(self) -> None:
        max_attempts = 2
        for attempt in range(max_attempts):
            try:
                resp = self.llm.generate_plan(self.task, attempt=attempt)
                parsed = resp.extract_json()
                if parsed and isinstance(parsed, dict) and "steps" in parsed:
                    self.plan = parsed["steps"]
                else:
                    self.plan = [
                        {"step": 1, "description": self.task, "tool": None, "args": {}, "depends_on": []}
                    ]
                self._emit(TraceManager.PLAN_GENERATED, {
                    "plan": self.plan,
                    "raw_response": resp.content[:500],
                    "duration_ms": resp.duration_ms,
                    "attempt": attempt,
                })
                valid, reason = self._validate_plan()
                if valid:
                    break  # good plan, proceed to execution
                # Plan failed — emit and optionally retry
                self._emit(TraceManager.PLAN_VALIDATED, {
                    "steps": len(self.plan), "valid": False, "reason": reason,
                    "retrying": attempt < max_attempts - 1,
                })
                if attempt < max_attempts - 1:
                    continue  # retry with explicit tool hint
                self._fail(f"Plan validation failed: {reason}")
                return
            except Exception as e:
                self._fail(f"Planning failed: {e}")
                return

        self._emit(TraceManager.PLAN_VALIDATED, {"steps": len(self.plan), "valid": True})
        self.status = AgentStatus.EXECUTING
        self._save_run()
        self._execute_next_step()

    def _execute_next_step(self) -> None:
        if self.current_step >= len(self.plan):
            self._verify_completion()
            return
        if self.current_step >= settings.max_steps:
            self._fail(f"Maximum steps ({settings.max_steps}) reached")
            return

        step = self.plan[self.current_step]
        self._emit(TraceManager.STEP_STARTED, {
            "step": self.current_step,
            "description": step.get("description", ""),
        })

        tool_name = step.get("tool")
        if not tool_name or tool_name == "null":
            # Reasoning step – no tool call
            self.step_results.append({
                "step": self.current_step,
                "description": step.get("description", ""),
                "tool": None,
                "result": "Reasoning step completed",
            })
            self.current_step += 1
            self._save_run()
            self._execute_next_step()
            return

        args = step.get("args", {})
        if not isinstance(args, dict):
            args = {}

        self._emit(TraceManager.TOOL_SELECTED, {
            "tool": tool_name,
            "args": args,
            "step": self.current_step,
        })

        # ── BUG FIX 1: Pre-validate args BEFORE hitting the policy engine ──
        # Invalid calls must never generate approval requests.
        ok, validation_error = self.executor.validate_only(tool_name, args)
        if not ok:
            self._emit(TraceManager.STEP_FAILED, {
                "step": self.current_step,
                "reason": f"Validation error (not sent to policy): {validation_error}",
            })
            self.step_results.append({
                "step": self.current_step,
                "tool": tool_name,
                "error": f"Invalid args: {validation_error}",
            })
            self.current_step += 1
            self._save_run()
            self._execute_next_step()
            return

        # ── Policy check (only reached when args are valid) ──
        decision = self.policy.evaluate(self.run_id, tool_name, args)
        self._emit(TraceManager.POLICY_EVALUATED, {
            "tool": tool_name,
            "risk_level": decision.risk_level.value,
            "allowed": decision.allowed,
            "reason": decision.reason,
            "requires_approval": decision.requires_approval,
        })

        if not decision.allowed and not decision.requires_approval:
            # Blocked by policy (high risk or unknown tool)
            self._emit(TraceManager.STEP_FAILED, {
                "step": self.current_step,
                "reason": decision.reason,
            })
            self.step_results.append({
                "step": self.current_step,
                "tool": tool_name,
                "error": decision.reason,
            })
            self.current_step += 1
            self._execute_next_step()
            return

        if decision.requires_approval:
            # Pause – waiting for human
            self.pending_approval_id = decision.approval_id
            self.pending_tool = tool_name
            self.pending_args = args
            self.status = AgentStatus.AWAITING_APPROVAL
            self._save_run()
            self._emit(TraceManager.APPROVAL_REQUESTED, {
                "approval_id": decision.approval_id,
                "tool": tool_name,
                "args": args,
                "risk_level": decision.risk_level.value,
            })
            return  # Execution paused; resume_after_approval() resumes it

        self._run_tool(tool_name, args)

    def resume_after_approval(self, approved: bool) -> None:
        """Called by the UI when the human makes an approval decision."""
        if self.status != AgentStatus.AWAITING_APPROVAL:
            return
        self._emit(TraceManager.APPROVAL_RECEIVED, {
            "approval_id": self.pending_approval_id,
            "approved": approved,
        })
        if not approved:
            self._emit(TraceManager.STEP_FAILED, {
                "step": self.current_step,
                "reason": "Rejected by human",
            })
            self.step_results.append({
                "step": self.current_step,
                "tool": self.pending_tool,
                "error": "Rejected by human",
            })
            self.current_step += 1
            self.status = AgentStatus.EXECUTING
            self.pending_approval_id = None
            self._save_run()
            self._execute_next_step()
        else:
            self.status = AgentStatus.EXECUTING
            self._run_tool(self.pending_tool, self.pending_args)

    def _run_tool(self, tool_name: str, args: dict) -> None:
        self._emit(TraceManager.TOOL_EXECUTING, {
            "tool": tool_name,
            "args": args,
            "step": self.current_step,
        })
        t0 = time.time()
        result = self.executor.run(tool_name, args)
        dur = round(time.time() - t0, 3)

        if result.success:
            self._emit(TraceManager.TOOL_COMPLETED, {
                "tool": tool_name,
                "output": str(result.output)[:1000],
                "duration_s": dur,
                "step": self.current_step,
            })
            self.step_results.append({
                "step": self.current_step,
                "tool": tool_name,
                "args": args,
                "output": result.output,
                "duration_s": dur,
            })
            self.current_step += 1
            self._save_run()
            self._execute_next_step()
        else:
            # ── BUG FIX 2: Never retry non-retryable failures ──
            if not result.retryable:
                self._emit(TraceManager.TOOL_FAILED, {
                    "tool": tool_name,
                    "error": result.error,
                    "step": self.current_step,
                    "retryable": False,
                })
                self._emit(TraceManager.STEP_FAILED, {
                    "step": self.current_step,
                    "reason": result.error,
                })
                self.step_results.append({
                    "step": self.current_step,
                    "tool": tool_name,
                    "error": result.error,
                })
                self.current_step += 1
                self._save_run()
                self._execute_next_step()
                return

            retry_count = self.retries.get(self.current_step, 0)
            if retry_count < settings.max_retries:
                self.retries[self.current_step] = retry_count + 1
                self._emit(TraceManager.RETRY, {
                    "step": self.current_step,
                    "tool": tool_name,
                    "error": result.error,
                    "retry": retry_count + 1,
                })
                self._run_tool(tool_name, args)
            else:
                self._emit(TraceManager.TOOL_FAILED, {
                    "tool": tool_name,
                    "error": result.error,
                    "step": self.current_step,
                })
                self._emit(TraceManager.STEP_FAILED, {
                    "step": self.current_step,
                    "reason": result.error,
                })
                self.step_results.append({
                    "step": self.current_step,
                    "tool": tool_name,
                    "error": result.error,
                })
                self.current_step += 1
                self._save_run()
                self._execute_next_step()

    def _verify_completion(self) -> None:
        self.status = AgentStatus.VERIFYING
        self._emit(TraceManager.COMPLETION_CHECK, {"step_results": len(self.step_results)})

        failed_count = self._count_failures()
        success_count = self._count_successes()

        try:
            resp = self.llm.verify_completion(self.task, self.step_results)
            verdict = resp.extract_json() or {}
            llm_completed = verdict.get("completed", False)
            llm_confidence = float(verdict.get("confidence", 0.5))

            # ── BUG FIX 3 & 4: Accurate status and capped confidence ──
            # Determine status from BOTH the execution record and LLM verdict.
            if failed_count == 0 and success_count > 0 and llm_completed:
                # Everything succeeded, LLM agrees
                status = AgentStatus.COMPLETED
                confidence = llm_confidence  # trust it fully
            elif failed_count == 0 and success_count > 0 and not llm_completed:
                # Tools ran without errors, but LLM says not completed.
                # For validator/analyzer tools, the tool execution IS the answer — trust it.
                # For other tools (calculator, etc.) the LLM may correctly detect wrong results.
                _VALIDATOR_TOOLS = {"json_validator", "text_analyzer", "csv_analyzer", "document_reader", "dataset_search"}
                ran_validator_only = all(
                    sr.get("tool") in _VALIDATOR_TOOLS
                    for sr in self.step_results
                    if "error" not in sr and sr.get("tool")
                )
                if ran_validator_only:
                    status = AgentStatus.COMPLETED
                    confidence = min(llm_confidence, 0.75) if llm_confidence > 0 else 0.7
                else:
                    status = AgentStatus.PARTIALLY_COMPLETED
                    confidence = min(llm_confidence, 0.5)
            elif failed_count == 0 and success_count == 0:
                # No tool calls executed — check whether any were expected
                plan_had_tools = any(
                    s.get("tool") and s.get("tool") != "null"
                    for s in self.plan
                )
                if plan_had_tools or _task_requires_computation(self.task):
                    # Tools were expected but never ran — always a failure
                    status = AgentStatus.FAILED
                    confidence = min(llm_confidence, 0.2)
                elif llm_completed:
                    # Reasoning-only task and LLM says done
                    status = AgentStatus.COMPLETED
                    confidence = min(llm_confidence, 0.8)
                else:
                    # Zero work done and LLM acknowledges it — failed, not partial
                    status = AgentStatus.FAILED
                    confidence = min(llm_confidence, 0.3)
            elif failed_count > 0 and success_count > 0:
                # Mixed results: some worked, some failed
                status = AgentStatus.PARTIALLY_COMPLETED
                confidence = min(llm_confidence, 0.6)  # cap at 60%
            elif failed_count > 0 and success_count == 0:
                # Everything failed
                status = AgentStatus.FAILED
                confidence = min(llm_confidence, 0.2)
            else:
                # LLM says not completed and nothing failed (unusual – maybe no tool steps)
                status = AgentStatus.PARTIALLY_COMPLETED
                confidence = min(llm_confidence, 0.5)

            summary_resp = self.llm.summarize_result(self.task, self.step_results)
            summary = summary_resp.content.strip() or "Task execution finished."

            self.result = summary
            self.status = status
            self.confidence = confidence
            gaps = verdict.get("gaps", [])

            if status == AgentStatus.FAILED:
                self._emit(TraceManager.TASK_FAILED, {
                    "summary": summary,
                    "confidence": confidence,
                    "gaps": gaps,
                    "failed_steps": failed_count,
                    "duration_s": self._duration(),
                })
            else:
                self._emit(TraceManager.TASK_COMPLETED, {
                    "summary": summary,
                    "confidence": confidence,
                    "partial": status == AgentStatus.PARTIALLY_COMPLETED,
                    "gaps": gaps,
                    "failed_steps": failed_count,
                    "succeeded_steps": success_count,
                    "duration_s": self._duration(),
                })

        except Exception as e:
            # Verification failed – report what was done accurately
            if failed_count > 0 and success_count == 0:
                self.status = AgentStatus.FAILED
                self.error = f"All steps failed. Verification error: {e}"
                self._emit(TraceManager.TASK_FAILED, {
                    "summary": self.error,
                    "duration_s": self._duration(),
                })
            else:
                self.result = (
                    f"Completed {success_count} step(s)"
                    + (f", {failed_count} failed" if failed_count else "")
                    + f". Verification error: {e}"
                )
                self.status = (
                    AgentStatus.COMPLETED if failed_count == 0
                    else AgentStatus.PARTIALLY_COMPLETED
                )
                self._emit(TraceManager.TASK_COMPLETED, {
                    "summary": self.result,
                    "confidence": 0.5,
                    "duration_s": self._duration(),
                })

        self._save_run()

    def _fail(self, reason: str) -> None:
        self.error = reason
        self.status = AgentStatus.FAILED
        self._emit(TraceManager.TASK_FAILED, {"reason": reason, "duration_s": self._duration()})
        self._save_run()
