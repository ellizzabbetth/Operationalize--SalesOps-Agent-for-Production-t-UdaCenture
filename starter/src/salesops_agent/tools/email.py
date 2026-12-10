"""Email tools. ``send_email`` is a fake send (JSON outbox) and is off by default."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from ..approval import consume
from ..data_access import CRMDataStore, load_json


def make_draft_tool(store: CRMDataStore) -> Callable:
    def draft_email(account_name_or_id: str, purpose: str) -> dict[str, Any]:
        """Draft a follow-up email. Does not send it."""
        account = store.resolve_account(account_name_or_id)
        if not account:
            return {"error": f"No account found for {account_name_or_id}"}

        contacts = store.contacts_for(account["account_id"])
        contact = next(
            (c for c in contacts if c.get("is_primary")),
            contacts[0] if contacts else None,
        )
        if not contact:
            return {"error": f"No contact found for account {account['name']}"}

        return {
            "to": contact["email"],
            "subject": f"Following up on {account['name']}",
            "body": (
                f"Hi {contact['first_name']},\n\n"
                f"I wanted to follow up regarding {purpose}.\n\n"
                "Best,\nUdaCenture SalesOps Agent\n"
            ),
            "status": "drafted",
        }

    return draft_email


def make_send_tool(outbox_path: Path) -> Callable:
    def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
        """Fake-send only after consuming an exact-action approval grant."""

        # Enforce approval at the side-effect boundary.
        # This must happen before reading or writing the outbox.
        consume(
            "send_email",
            {"to": to, "subject": subject, "body": body},
        )

        outbox = load_json(outbox_path) if outbox_path.exists() else []
        message = {
            "to": to,
            "subject": subject,
            "body": body,
            "status": "sent",
        }
        outbox.append(message)
        outbox_path.write_text(
            json.dumps(outbox, indent=2),
            encoding="utf-8",
        )
        return {"status": "sent", "message": message}

    return send_email
