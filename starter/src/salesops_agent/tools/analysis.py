"""Sandboxed analysis over approved CRM datasets."""

from __future__ import annotations

from typing import Any, Callable

from ..data_access import CRMDataStore
from ..sandbox import run_sandboxed


def make_analysis_tool(store: CRMDataStore) -> Callable:
    def analyze_crm_data(code: str) -> dict[str, Any]:
        """Run Python analysis over approved, sanitized CRM datasets.

        Assign the final answer to a variable named result.
        """

        datasets = {
            "accounts": store.accounts,
            "opportunities": store.opportunities,
            "activities": store.activities,
            "support_tickets": store.support_tickets,
            "product_usage": store.product_usage,
            "contacts": [
                {key: value for key, value in contact.items() if key != "email"}
                for contact in store.contacts
            ],
        }

        # The registry contract requires a variable named result.
        code_to_run = code.rstrip() + "\n\nprint(result)\n"

        return run_sandboxed(
            code=code_to_run,
            datasets=datasets,
            timeout_seconds=5,
            max_output_chars=8000,
        )

    return analyze_crm_data