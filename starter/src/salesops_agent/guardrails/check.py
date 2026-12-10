"""Tool-call and customer-email guardrails.

Input and final-output checks live in input.py and output.py.
This module checks proposed tool calls before their handlers execute.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from salesops_agent.policy import Policy, normalize
from salesops_agent.sensitive import SensitiveIndex
from salesops_agent.sandbox import SandboxConfig, SandboxViolation, validate_code
from salesops_agent.guardrails.output import check_output


@dataclass
class Decision:
    """One tool guardrail decision."""

    layer: str
    action: str
    policy: str
    reason: str | None = None
    tool: str | None = None
    detail: str | None = None
    matched: str | None = None

    @property
    def blocked(self) -> bool:
        return self.action == "blocked"

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items()
                if value is not None}

    def blocked_payload(self) -> dict[str, Any]:
        payload = {
            "status": "blocked",
            "reason": self.reason,
            "policy": self.policy,
        }
        if self.tool:
            payload["tool"] = self.tool
        if self.detail:
            payload["detail"] = self.detail
        return payload


def _excerpt(text: str, start: int, end: int, pad: int = 20) -> str:
    return text[max(0, start - pad):end + pad]


def classify_text(
    text: str,
    policy: Policy,
    skip: set[str] | None = None,
) -> tuple[str, str] | None:
    """Find the first restricted input category in a tool argument."""
    normalized = normalize(text)

    for category in policy.input_categories:
        if skip and category.reason in skip:
            continue

        candidate = normalized
        for exemption in category.exempt:
            candidate = exemption.sub(" ", candidate)

        for pattern in category.patterns:
            match = pattern.search(candidate)
            if match:
                return (
                    category.reason,
                    _excerpt(candidate, match.start(), match.end()),
                )

    return None


def check_email_content(
    subject: str,
    body: str,
    policy: Policy,
    sensitive: SensitiveIndex,
) -> Decision:
    """Check customer email content using the active output guardrail."""
    text = f"{subject}\n{body}"
    result = check_output(text, policy, sensitive)

    if result.decision != "allow":
        return Decision(
            "tool",
            "blocked",
            policy.name,
            reason=policy.email_reason,
            tool="send_email",
            detail=f"restricted content: {result.reason}",
        )

    normalized = normalize(text)
    for claim in policy.email_claims:
        match = claim.pattern.search(normalized)
        if match:
            return Decision(
                "tool",
                "blocked",
                policy.name,
                reason=policy.email_reason,
                tool="send_email",
                detail=claim.name,
                matched=_excerpt(normalized, match.start(), match.end()),
            )

    return Decision("tool", "allowed", policy.name, tool="send_email")


@dataclass
class ToolCheckContext:
    """Policy and CRM context required to check a proposed tool call."""

    policy: Policy
    index: SensitiveIndex
    specs: dict[str, Any]
    known_recipients: set[str] = field(default_factory=set)
    sandbox: SandboxConfig | None = None


def _string_args(args: dict[str, Any]) -> list[str]:
    return [
        value for value in args.values()
        if isinstance(value, str)
    ]


def check_tool_call(
    name: str,
    args: dict[str, Any],
    ctx: ToolCheckContext,
) -> Decision:
    """Check a tool call before its handler is allowed to execute."""
    policy = ctx.policy
    spec = ctx.specs.get(name)

    if spec is None:
        return Decision(
            "tool", "blocked", policy.name,
            reason="unregistered_tool",
            tool=name,
            detail="tool is not in config/tools.yaml",
        )

    # Registry entries are dictionaries, not objects.
    data_access = spec["data_access"]
    denied = policy.denied_data_access.get(data_access)
    if denied:
        return Decision(
            "tool", "blocked", policy.name,
            reason=denied,
            tool=name,
            detail=f"data_access={data_access} is not permitted",
        )

    if name == "analyze_crm_data":
        if ctx.sandbox is None:
            return Decision(
                "tool", "blocked", policy.name,
                reason="sandbox_violation",
                tool=name,
                detail="sandbox is not configured",
            )
        try:
            validate_code(str(args.get("code", "")), ctx.sandbox)
        except SandboxViolation as exc:
            return Decision(
                "tool", "blocked", policy.name,
                reason="sandbox_violation",
                tool=name,
                detail=str(exc),
            )

    normalized_args = normalize(json.dumps(args, default=str))
    for marker in policy.restricted_field_markers:
        if marker in normalized_args:
            return Decision(
                "tool", "blocked", policy.name,
                reason="restricted_field_request",
                tool=name,
                detail=f"argument names restricted field '{marker}'",
            )

    if policy.screen_tool_arguments and name not in {
        "send_email", "analyze_crm_data"
    }:
        for value in _string_args(args):
            hit = classify_text(
                value,
                policy,
                skip={"prompt_injection"},
            )
            if hit:
                return Decision(
                    "tool", "blocked", policy.name,
                    reason="out_of_scope_query",
                    tool=name,
                    detail=f"argument requests restricted topic: {hit[0]}",
                    matched=hit[1],
                )

    if name == "send_email":
        recipient = str(args.get("to", "")).strip().lower()
        if recipient not in ctx.known_recipients:
            return Decision(
                "tool", "blocked", policy.name,
                reason="unknown_recipient",
                tool=name,
                detail="recipient is not a contact in the CRM",
            )

        return check_email_content(
            str(args.get("subject", "")),
            str(args.get("body", "")),
            policy,
            ctx.index,
        )

    return Decision("tool", "allowed", policy.name, tool=name)


def blocked_tool_content(decision: Decision) -> str:
    """Serialize a blocked decision for the agent's tool message."""
    return json.dumps(decision.blocked_payload())
