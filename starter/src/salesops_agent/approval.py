"""Human-in-the-loop approval: single-use grants bound to the exact action approved.

High-risk tools require an explicit approval decision. The email outbox also
checks and consumes a grant bound to the exact recipient, subject, and body,
so a tool cannot bypass approval by calling the sending function directly.

A grant:
- Applies to exactly one tool and its exact arguments.
- Can be consumed only once.
- Is removed when its execution scope exits.
- Cannot authorize a different email or a second send.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
import inspect
from typing import Any, Iterator

VALID_DECISIONS = ("approve", "reject")

_current_grant: contextvars.ContextVar["ApprovalGrant | None"] = (
    contextvars.ContextVar("approval_grant", default=None)
)


class ApprovalRequired(PermissionError):
    """Raised when a high-risk action lacks a valid approval grant."""


def action_hash(tool: str, args: dict[str, Any]) -> str:
    """Return a stable hash of a tool name and its arguments."""
    canonical = json.dumps(
        {"tool": tool, "args": args},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class ApprovalGrant:
    """Permission to perform exactly one specific action, once."""

    tool: str
    digest: str
    source: str
    used: bool = field(default=False)


@contextmanager
def grant_scope(
    tool: str,
    args: dict[str, Any],
    source: str,
) -> Iterator[ApprovalGrant]:
    """Make an exact-action grant available while the tool executes."""
    grant = ApprovalGrant(
        tool=tool,
        digest=action_hash(tool, args),
        source=source,
    )
    token = _current_grant.set(grant)

    try:
        yield grant
    finally:
        _current_grant.reset(token)


def consume(tool: str, args: dict[str, Any]) -> ApprovalGrant:
    """Consume the current grant or raise ApprovalRequired."""
    grant = _current_grant.get()

    if grant is None:
        raise ApprovalRequired(
            f"{tool} requires human approval; none was given for this action"
        )

    if grant.used:
        raise ApprovalRequired(
            f"the approval for {tool} has already been used"
        )

    if grant.tool != tool or grant.digest != action_hash(tool, args):
        raise ApprovalRequired(
            f"the approval given does not match this {tool} action"
        )

    grant.used = True
    return grant


def normalize_decision(value: Any) -> tuple[str, str]:
    """Normalize a decision into (decision, source).

    Unknown or missing decisions fail closed as rejections.
    """
    if isinstance(value, dict):
        decision = str(value.get("decision", "")).lower()
        source = str(value.get("source", "unknown"))
    else:
        decision = str(value).lower()
        source = "unknown"

    if decision not in VALID_DECISIONS:
        return (
            "reject",
            f"{source} (unrecognized decision {decision!r} treated as reject)",
        )

    return decision, source


class ApprovalGate:
    """Single-use approval decision for registry-marked high-risk tools."""

    def __init__(self, decision: Any = None, event_recorder=None):
        self.decision, self.source = normalize_decision(decision)
        self.approval_available = decision is not None
        self.used = False
        self.event_recorder = event_recorder

    def _record(self, event: str, **fields: Any) -> None:
        """Record an approval event without exposing action contents."""
        if self.event_recorder is not None:
            self.event_recorder(event, **fields)

    def wrap(self, tool_name: str, function):
        """Wrap a high-risk tool; fail closed unless this run approves it."""
        signature = inspect.signature(function)

        @wraps(function)
        def guarded(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            action_args = dict(bound.arguments)
            digest = action_hash(tool_name, action_args)

            self._record(
                "approval_requested",
                tool=tool_name,
                action_hash=digest,
            )

            if not self.approval_available:
                self._record(
                    "approval_rejected",
                    tool=tool_name,
                    action_hash=digest,
                    reason="no_decision_supplied",
                )
                return {
                    "status": "blocked",
                    "reason": "human approval is required",
                    "tool": tool_name,
                }

            if self.used:
                self._record(
                    "approval_rejected",
                    tool=tool_name,
                    action_hash=digest,
                    reason="approval_already_used",
                )
                return {
                    "status": "blocked",
                    "reason": "approval has already been used",
                    "tool": tool_name,
                }

            if self.decision != "approve":
                self.used = True
                self._record(
                    "approval_rejected",
                    tool=tool_name,
                    action_hash=digest,
                    reason="rejected",
                )
                return {
                    "status": "blocked",
                    "reason": "the action was rejected",
                    "tool": tool_name,
                }

            self.used = True
            self._record(
                "approval_approved",
                tool=tool_name,
                action_hash=digest,
                source=self.source,
            )

            with grant_scope(
                tool_name,
                action_args,
                source=self.source,
            ):
                # send_email consumes the grant at the outbox boundary.
                # Other high-risk tools consume it before execution.
                if tool_name != "send_email":
                    consume(tool_name, action_args)

                return function(*args, **kwargs)

        return guarded
