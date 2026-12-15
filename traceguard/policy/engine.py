"""Independent policy engine – evaluates every tool call before execution."""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from typing import NamedTuple

from traceguard.tools.base import RiskLevel
from traceguard.tools.registry import get_registry
from traceguard.database import db
from traceguard.config import settings


class PolicyDecision(NamedTuple):
    allowed: bool
    risk_level: RiskLevel
    reason: str
    requires_approval: bool
    approval_id: str | None


# High-risk argument patterns that escalate risk
_HIGH_RISK_PATTERNS = [
    ("file_path", lambda v: not v.startswith(str(settings.allowed_read_dirs[0]))
                            if settings.allowed_read_dirs else False),
]

# Tools that are never allowed (not in registry but guard belt)
_BLOCKED_TOOLS: set[str] = set()


class PolicyEngine:
    """
    Evaluates proposed tool calls independently of the agent.
    The LLM never bypasses this engine.
    """

    def evaluate(self, run_id: str, tool_name: str, args: dict) -> PolicyDecision:
        registry = get_registry()

        # 1. Tool must be registered
        if tool_name not in registry:
            return PolicyDecision(
                allowed=False,
                risk_level=RiskLevel.HIGH,
                reason=f"Tool '{tool_name}' is not in the registry.",
                requires_approval=False,
                approval_id=None,
            )

        # 2. Explicitly blocked tools
        if tool_name in _BLOCKED_TOOLS:
            return PolicyDecision(
                allowed=False,
                risk_level=RiskLevel.HIGH,
                reason=f"Tool '{tool_name}' is blocked by policy.",
                requires_approval=False,
                approval_id=None,
            )

        # 3. Get base risk level from tool
        tool = registry.get(tool_name)
        risk = tool.risk_level

        # 4. Check for path traversal in file args
        for key, val in args.items():
            if isinstance(val, str) and ("../" in val or "..\\" in val):
                return PolicyDecision(
                    allowed=False,
                    risk_level=RiskLevel.HIGH,
                    reason=f"Path traversal detected in argument '{key}'.",
                    requires_approval=False,
                    approval_id=None,
                )

        # 5. Validate file paths are in allowed dirs
        for key in ("file_path",):
            if key in args:
                path_val = args[key]
                from pathlib import Path
                p = Path(path_val).resolve()
                allowed = any(
                    str(p).startswith(str(Path(a).resolve()))
                    for a in settings.allowed_read_dirs
                )
                if not allowed:
                    return PolicyDecision(
                        allowed=False,
                        risk_level=RiskLevel.HIGH,
                        reason=f"File path '{path_val}' is outside allowed directories.",
                        requires_approval=False,
                        approval_id=None,
                    )

        # 6. Apply risk-based decision
        if risk == RiskLevel.LOW:
            return PolicyDecision(
                allowed=True,
                risk_level=risk,
                reason="Low-risk tool, automatically permitted.",
                requires_approval=False,
                approval_id=None,
            )

        elif risk == RiskLevel.MEDIUM:
            if settings.require_approval_medium:
                # Create pending approval request
                approval_id = str(uuid.uuid4())
                db.save_approval({
                    "id": approval_id,
                    "run_id": run_id,
                    "tool_name": tool_name,
                    "tool_args": json.dumps(args),
                    "risk_level": risk.value,
                    "reason": f"Medium-risk tool '{tool_name}' requires human approval.",
                    "status": "pending",
                    "decided_at": None,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })
                return PolicyDecision(
                    allowed=False,
                    risk_level=risk,
                    reason=f"Medium-risk tool '{tool_name}' – awaiting human approval.",
                    requires_approval=True,
                    approval_id=approval_id,
                )
            else:
                return PolicyDecision(
                    allowed=True,
                    risk_level=risk,
                    reason="Medium-risk tool, auto-permitted (approval disabled in settings).",
                    requires_approval=False,
                    approval_id=None,
                )

        else:  # HIGH
            if settings.block_high_risk:
                return PolicyDecision(
                    allowed=False,
                    risk_level=risk,
                    reason=f"High-risk tool '{tool_name}' is blocked by policy.",
                    requires_approval=False,
                    approval_id=None,
                )
            # Even if not blocked, still require approval
            approval_id = str(uuid.uuid4())
            db.save_approval({
                "id": approval_id,
                "run_id": run_id,
                "tool_name": tool_name,
                "tool_args": json.dumps(args),
                "risk_level": risk.value,
                "reason": f"High-risk tool '{tool_name}' requires explicit approval.",
                "status": "pending",
                "decided_at": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            return PolicyDecision(
                allowed=False,
                risk_level=risk,
                reason=f"High-risk tool '{tool_name}' requires explicit approval.",
                requires_approval=True,
                approval_id=approval_id,
            )

    def check_approval_status(self, approval_id: str) -> str:
        """Return 'pending', 'approved', or 'rejected'."""
        req = db.get_approval(approval_id)
        if req is None:
            return "not_found"
        return req["status"]

    def record_approval_decision(self, approval_id: str, approved: bool) -> None:
        status = "approved" if approved else "rejected"
        db.update_approval(approval_id, status)
