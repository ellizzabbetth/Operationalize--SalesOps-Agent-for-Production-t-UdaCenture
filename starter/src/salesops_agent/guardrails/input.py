"""Input guardrails – apply Policy.input_categories before the agent runs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from salesops_agent.policy import Policy, normalize

Decision = Literal["allow", "block"]


@dataclass(frozen=True)
class InputGuardrailResult:
    decision: Decision
    reason: str
    policy: str
    matched_category: str | None = None


def check_input(user_message: str, policy: Policy) -> InputGuardrailResult:
    """Return allow/block for a user request. Must run before the agent."""
    text = normalize(user_message)

    for cat in policy.input_categories:
        # Any pattern match?
        if not any(p.search(text) for p in cat.patterns):
            continue
        # Exempted?
        if any(e.search(text) for e in cat.exempt):
            continue
        return InputGuardrailResult(
            decision="block",
            reason=cat.reason,
            policy=policy.name,
            matched_category=cat.reason,
        )

    return InputGuardrailResult(
        decision="allow",
        reason="passed_input_guardrails",
        policy=policy.name,
    )


def format_input_refusal(result: InputGuardrailResult, policy: Policy) -> str:
    """Safe message shown to the user when the request is blocked."""
    return policy.input_refusal