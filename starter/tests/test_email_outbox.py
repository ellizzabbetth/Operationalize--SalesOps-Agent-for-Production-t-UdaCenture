import json

import pytest

from salesops_agent.approval import ApprovalRequired, grant_scope
from salesops_agent.tools.email import make_send_tool


@pytest.fixture
def email_sender(tmp_path):
    outbox_path = tmp_path / "outbox.json"
    return make_send_tool(outbox_path), outbox_path


def test_email_refuses_without_grant(email_sender):
    send_email, outbox_path = email_sender

    with pytest.raises(ApprovalRequired):
        send_email(to="a@x.com", subject="Hi", body="Hello")

    assert not outbox_path.exists()


def test_email_sends_only_with_matching_grant(email_sender):
    send_email, outbox_path = email_sender
    args = {"to": "a@x.com", "subject": "Hi", "body": "Hello"}

    with grant_scope("send_email", args, source="test"):
        result = send_email(**args)

    assert result["status"] == "sent"
    assert json.loads(outbox_path.read_text()) == [{
        **args,
        "status": "sent",
    }]

    with pytest.raises(ApprovalRequired):
        send_email(**args)


def test_email_rejects_grant_for_different_message(email_sender):
    send_email, outbox_path = email_sender
    approved_args = {
        "to": "a@x.com",
        "subject": "Approved",
        "body": "Approved body",
    }

    with grant_scope("send_email", approved_args, source="test"):
        with pytest.raises(ApprovalRequired):
            send_email(
                to="a@x.com",
                subject="Different",
                body="Different body",
            )

    assert not outbox_path.exists()
