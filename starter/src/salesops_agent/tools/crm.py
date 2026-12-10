"""Read-only CRM tools."""

from __future__ import annotations

from typing import Any, Callable

from ..data_access import CRMDataStore

CLOSED_STAGES = {"Closed Won", "Closed Lost"}


def make_crm_tools(store: CRMDataStore) -> list[Callable]:
    def lookup_account(account_name_or_id: str) -> dict[str, Any]:
        """Look up a B2B account by account ID or account name."""
        account = store.resolve_account(account_name_or_id)
        if not account:
            return {"error": f"No account found for {account_name_or_id}"}
        return account

    def lookup_account_context(account_name_or_id: str) -> dict[str, Any]:
        """Return account context: contacts, opportunities, activities, tickets, product usage."""
        account = store.resolve_account(account_name_or_id)
        if not account:
            return {"error": f"No account found for {account_name_or_id}"}
        account_id = account["account_id"]
        return {
            "account": account,
            "contacts": store.contacts_for(account_id),
            "opportunities": store.opportunities_for(account_id),
            "activities": store.activities_for(account_id),
            "support_tickets": store.tickets_for(account_id),
            "product_usage": store.usage_for(account_id),
        }

    def list_open_opportunities(stage: str | None = None) -> list[dict[str, Any]]:
        """List open opportunities, optionally filtered by stage."""
        results = [o for o in store.opportunities if o["stage"] not in CLOSED_STAGES]
        if stage:
            results = [o for o in results if o["stage"].lower() == stage.lower()]
        return results

    def summarize_pipeline() -> dict[str, Any]:
        """Summarize opportunity count and value by stage."""
        summary: dict[str, dict[str, Any]] = {}
        for opp in store.opportunities:
            bucket = summary.setdefault(opp["stage"], {"count": 0, "amount_usd": 0})
            bucket["count"] += 1
            bucket["amount_usd"] += opp["amount_usd"]
        return summary

    return [lookup_account, lookup_account_context, list_open_opportunities, summarize_pipeline]
