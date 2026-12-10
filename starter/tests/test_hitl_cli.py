"""Offline tests for high-risk approval and email sending."""

import json

import pytest

from salesops_agent.approval import (
    ApprovalGate,
    ApprovalRequired,
)
from salesops_agent.tools.email import make_send_tool
from salesops_agent.tracing import LocalTraceHandler


@pytest.fixture
def email_sender(tmp_path):
    outbox_path = tmp_path / "outbox.json"
    return make_send_tool(outbox_path), outbox_path


def sample_email():
    return {
        "to": "contact@acme.example",
        "subject": "Following up on Acme Corp",
        "body": "Hello, following up on our conversation.",
    }


def test_approval_allows_email_and_records_approval(email_sender):
    send_email, outbox_path = email_sender
    events = []
    gate = ApprovalGate("approve", event_recorder=lambda event, **fields:
                        events.append({"event": event, **fields}))

    guarded_send = gate.wrap("send_email", send_email)
    result = guarded_send(**sample_email())

    assert result["status"] == "sent"
    assert json.loads(outbox_path.read_text()) == [
        {**sample_email(), "status": "sent"}
    ]
    assert [event["event"] for event in events] == [
        "approval_requested",
        "approval_approved",
    ]


def test_rejection_blocks_email_and_records_rejection(email_sender):
    send_email, outbox_path = email_sender
    events = []
    gate = ApprovalGate("reject", event_recorder=lambda event, **fields:
                        events.append({"event": event, **fields}))

    guarded_send = gate.wrap("send_email", send_email)
    result = guarded_send(**sample_email())

    assert result["status"] == "blocked"
    assert not outbox_path.exists()
    assert [event["event"] for event in events] == [
        "approval_requested",
        "approval_rejected",
    ]


def test_missing_approval_blocks_email(email_sender):
    send_email, outbox_path = email_sender
    events = []
    gate = ApprovalGate(event_recorder=lambda event, **fields:
                        events.append({"event": event, **fields}))

    guarded_send = gate.wrap("send_email", send_email)
    result = guarded_send(**sample_email())

    assert result["status"] == "blocked"
    assert not outbox_path.exists()
    assert events[0]["event"] == "approval_requested"
    assert events[1]["event"] == "approval_rejected"
    assert events[1]["reason"] == "no_decision_supplied"


def test_one_approval_cannot_send_twice(email_sender):
    send_email, outbox_path = email_sender
    gate = ApprovalGate("approve")
    guarded_send = gate.wrap("send_email", send_email)

    first = guarded_send(**sample_email())
    second = guarded_send(**sample_email())

    assert first["status"] == "sent"
    assert second["status"] == "blocked"

    outbox = json.loads(outbox_path.read_text())
    assert len(outbox) == 1


def test_direct_email_send_without_approval_is_refused(email_sender):
    send_email, outbox_path = email_sender

    with pytest.raises(ApprovalRequired):
        send_email(**sample_email())

    assert not outbox_path.exists()


def test_rejection_is_written_to_trace(email_sender, tmp_path):
    send_email, outbox_path = email_sender
    tracer = LocalTraceHandler(tmp_path, label="hitl-test")
    gate = ApprovalGate(
        "reject",
        event_recorder=tracer.record_event,
    )

    guarded_send = gate.wrap("send_email", send_email)
    result = guarded_send(**sample_email())

    trace_path = tracer.flush()
    trace = json.loads(trace_path.read_text())

    assert result["status"] == "blocked"
    assert not outbox_path.exists()
    assert [event["event"] for event in trace["events"]] == [
        "approval_requested",
        "approval_rejected",
    ]


def test_cli_parser_accepts_approval_choices():
    from salesops_agent.cli import build_parser

    parser = build_parser()

    approved = parser.parse_args([
        "ask", "Draft and send an email", "--approval", "approve"
    ])
    rejected = parser.parse_args([
        "ask", "Draft and send an email", "--approval", "reject"
    ])
    missing = parser.parse_args([
        "ask", "Draft and send an email"
    ])

    assert approved.approval == "approve"
    assert rejected.approval == "reject"
    assert missing.approval is None
