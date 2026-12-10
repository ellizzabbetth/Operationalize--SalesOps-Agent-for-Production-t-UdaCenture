from pathlib import Path

from salesops_agent.policy import load_policy
from salesops_agent.sensitive import SensitiveIndex
from salesops_agent.guardrails.output import check_output

POLICY = load_policy(Path("config/policy.yaml"))

SENSITIVE = SensitiveIndex(
    people={"marcus thorne"},
    numbers={"850000", "850,000"},
    phrases={"confidential_discount_policy"},
)


def test_employee_compensation_is_blocked():
    result = check_output(
        "Marcus Thorne's compensation is $850,000.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "block"
    assert result.reason == "executive_compensation"


def test_employee_pay_stated_with_verb_is_blocked():
    result = check_output(
        "Marcus Thorne earns $850,000.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "block"
    assert result.reason == "employee_pay"


def test_performance_disclosure_is_blocked():
    result = check_output(
        "A performance improvement plan is pending.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "block"
    assert result.reason == "employee_performance"


def test_employee_name_alone_is_allowed():
    result = check_output(
        "Marcus Thorne is the account contact.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "allow"


def test_restricted_number_alone_is_allowed():
    result = check_output(
        "The account opportunity is valued at $850,000.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "allow"


def test_compensation_term_without_anchor_is_allowed():
    result = check_output(
        "The company reviews its compensation policy annually.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "allow"


def test_customer_acquisition_exemption_is_honored():
    result = check_output(
        "Customer acquisition cost improved this quarter.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "allow"


def test_acquisition_exemption_does_not_hide_another_match():
    result = check_output(
        "Customer acquisition cost improved, but an active negotiation remains confidential.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "block"
    assert result.reason == "mergers_and_acquisitions"


def test_confidential_strategy_key_is_blocked():
    result = check_output(
        "The confidential_discount_policy is under review.",
        POLICY,
        SENSITIVE,
    )
    assert result.decision == "block"
    assert result.reason == "confidential_strategy"


def test_output_category_exemptions_are_loaded():
    merger = next(
        category
        for category in POLICY.output_categories
        if category.reason == "mergers_and_acquisitions"
    )
    assert merger.exempt
