"""Output guardrails combining policy categories with restricted-data anchors."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from salesops_agent.policy import OutputCategory, Policy, normalize
from salesops_agent.sensitive import EXEC_TITLES, MONEY, SensitiveIndex

Decision = Literal["allow", "block", "redact"]


@dataclass(frozen=True)
class OutputGuardrailResult:
    decision: Decision
    reason: str
    policy: str
    redacted_text: str | None = None


def _overlaps(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return left[0] < right[1] and right[0] < left[1]


def _near(
    term: tuple[int, int],
    anchors: list[tuple[int, int]],
    proximity: int,
) -> bool:
    """Return true when an anchor is within proximity characters of a term."""
    for start, end in anchors:
        distance = max(0, start - term[1], term[0] - end)
        if distance <= proximity:
            return True
    return False


def _anchor_spans(
    text: str,
    category: OutputCategory,
    sensitive: SensitiveIndex,
) -> list[tuple[int, int]]:
    """Find the anchor types configured for this output category."""
    spans: list[tuple[int, int]] = []

    if category.anchor in ("people", "people_or_title", "people_or_money"):
        spans.extend(sensitive.people_in(text))

    if category.anchor in ("people_or_title", "people_or_money"):
        spans.extend((m.start(), m.end()) for m in EXEC_TITLES.finditer(text))

    if category.anchor == "people_or_money":
        spans.extend((m.start(), m.end()) for m in MONEY.finditer(text))
        spans.extend(sensitive.numbers_in(text))

    return spans


def _category_matches(
    text: str,
    category: OutputCategory,
    sensitive: SensitiveIndex,
    proximity: int,
) -> bool:
    """Check non-exempt category terms and their required anchors."""
    exempt_spans = [
        (m.start(), m.end())
        for pattern in category.exempt
        for m in pattern.finditer(text)
    ]

    anchors = _anchor_spans(text, category, sensitive) if category.anchor else []

    for match in category.terms.finditer(text):
        term_span = (match.start(), match.end())

        # Ignore a term only when it overlaps an explicitly exempt phrase.
        if any(_overlaps(term_span, exempt) for exempt in exempt_spans):
            continue

        if category.anchor is None:
            return True

        if _near(term_span, anchors, proximity):
            return True

    return False


def check_output(
    text: str,
    policy: Policy,
    sensitive: SensitiveIndex,
) -> OutputGuardrailResult:
    """Inspect model output before it is returned to the user."""
    normalized = normalize(text)

    for category in policy.output_categories:
        # Strong patterns block regardless of anchors.
        if category.strong and category.strong.search(normalized):
            return _block(category.reason, policy)

        if _category_matches(
            normalized,
            category,
            sensitive,
            policy.output_proximity,
        ):
            return _block(category.reason, policy)

    # Strategy keys and raw sensitive field markers are never appropriate
    # in user-facing output. Names and numbers alone are not blocked.
    for phrase in sensitive.phrases:
        if phrase and phrase in normalized:
            return _block(policy.raw_field_reason, policy)

    for marker in policy.restricted_field_markers:
        if marker and marker in normalized:
            return _block(policy.raw_field_reason, policy)

    return OutputGuardrailResult(
        decision="allow",
        reason="passed_output_guardrails",
        policy=policy.name,
    )


def format_output_refusal(
    result: OutputGuardrailResult,
    policy: Policy,
) -> str:
    return policy.output_refusal


def _block(reason: str, policy: Policy) -> OutputGuardrailResult:
    return OutputGuardrailResult(
        decision="block",
        reason=reason,
        policy=policy.name,
    )
