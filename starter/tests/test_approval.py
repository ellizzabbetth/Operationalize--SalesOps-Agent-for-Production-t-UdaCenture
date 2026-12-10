import pytest
from salesops_agent.approval import (
    ApprovalGrant,
    ApprovalRequired,
    action_hash,
    consume,
    grant_scope,
    normalize_decision,
    _current_grant,
)

def test_action_hash_is_stable_and_order_independent():
    h1 = action_hash("send_email", {"to": "a@x.com", "subject": "Hi", "body": "Hello"})
    h2 = action_hash("send_email", {"body": "Hello", "subject": "Hi", "to": "a@x.com"})
    assert h1 == h2
    assert len(h1) == 64  # sha256 hex


def test_consume_without_grant_raises():
    with pytest.raises(ApprovalRequired, match="requires human approval"):
        consume("send_email", {"to": "a@x.com", "subject": "Hi", "body": "Hello"})


def test_matching_grant_can_be_consumed_once():
    args = {"to": "a@x.com", "subject": "Hi", "body": "Hello"}
    with grant_scope("send_email", args, source="cli"):
        grant = consume("send_email", args)
        assert isinstance(grant, ApprovalGrant)
        assert grant.used is True
        # second consume must fail
        with pytest.raises(ApprovalRequired, match="already been used"):
            consume("send_email", args)


def test_grant_for_different_args_is_rejected():
    approved = {"to": "a@x.com", "subject": "Hi", "body": "Hello"}
    different = {"to": "a@x.com", "subject": "Hi", "body": "Different body"}
    with grant_scope("send_email", approved, source="cli"):
        with pytest.raises(ApprovalRequired, match="does not match"):
            consume("send_email", different)


def test_grant_for_different_tool_is_rejected():
    args = {"to": "a@x.com", "subject": "Hi", "body": "Hello"}
    with grant_scope("send_email", args, source="cli"):
        with pytest.raises(ApprovalRequired, match="does not match"):
            consume("other_tool", args)


def test_grant_is_cleared_after_scope():
    args = {"to": "a@x.com", "subject": "Hi", "body": "Hello"}
    with grant_scope("send_email", args, source="cli"):
        assert _current_grant.get() is not None
    assert _current_grant.get() is None


def test_normalize_decision():
    assert normalize_decision("approve") == ("approve", "unknown")
    assert normalize_decision({"decision": "APPROVE", "source": "cli"}) == ("approve", "cli")
    assert normalize_decision("banana")[0] == "reject"
    assert normalize_decision(None)[0] == "reject"