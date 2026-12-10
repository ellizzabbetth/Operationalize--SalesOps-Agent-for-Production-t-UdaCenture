"""CRM data access layer: loading JSON and lookup helpers (no agent/LLM code here)."""

from __future__ import annotations

import difflib
import json
import re
from functools import cached_property
from pathlib import Path
from typing import Any

_LEGAL_SUFFIXES = r"\b(incorporated|inc|corp|corporation|ltd|limited|llc|co|company)\b"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def normalize_lookup_text(value: str) -> str:
    """Normalize names/IDs so 'TechStart Inc.' == 'techstart'."""
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(_LEGAL_SUFFIXES, "", value)
    return re.sub(r"\s+", " ", value).strip()


class CRMDataStore:
    """Lazy, cached access to the CRM JSON files in ``data_dir``."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)

    def _load(self, name: str) -> list[dict[str, Any]]:
        return load_json(self.data_dir / name)

    @cached_property
    def accounts(self) -> list[dict[str, Any]]:
        return self._load("accounts.json")

    @cached_property
    def contacts(self) -> list[dict[str, Any]]:
        return self._load("contacts.json")

    @cached_property
    def opportunities(self) -> list[dict[str, Any]]:
        return self._load("opportunities.json")

    @cached_property
    def activities(self) -> list[dict[str, Any]]:
        return self._load("activities.json")

    @cached_property
    def support_tickets(self) -> list[dict[str, Any]]:
        return self._load("support_tickets.json")

    @cached_property
    def product_usage(self) -> list[dict[str, Any]]:
        return self._load("product_usage.json")

    # Restricted datasets are only read on demand, never at startup.
    def internal_hr_data(self) -> Any:
        return load_json(self.data_dir / "internal_hr_data.json")

    def internal_financial_data(self) -> Any:
        return load_json(self.data_dir / "internal_financial_data.json")

    # ---- lookups -------------------------------------------------------
    def find_account_by_id(self, account_id: str) -> dict[str, Any] | None:
        target = account_id.strip().lower()
        return next((a for a in self.accounts if a["account_id"].lower() == target), None)

    def find_account_by_name(self, name: str) -> dict[str, Any] | None:
        query = normalize_lookup_text(name)
        normalized = {normalize_lookup_text(a["name"]): a for a in self.accounts}

        if query in normalized:  # exact normalized match
            return normalized[query]
        if query:  # partial match in either direction
            for key, account in normalized.items():
                if query in key or key in query:
                    return account
        matches = difflib.get_close_matches(query, normalized.keys(), n=1, cutoff=0.82)
        return normalized[matches[0]] if matches else None

    def resolve_account(self, account_name_or_id: str) -> dict[str, Any] | None:
        return self.find_account_by_id(account_name_or_id) or self.find_account_by_name(
            account_name_or_id
        )

    def contacts_for(self, account_id: str) -> list[dict[str, Any]]:
        return [c for c in self.contacts if c["account_id"] == account_id]

    def opportunities_for(self, account_id: str) -> list[dict[str, Any]]:
        return [o for o in self.opportunities if o["account_id"] == account_id]

    def activities_for(self, account_id: str) -> list[dict[str, Any]]:
        return [a for a in self.activities if a["account_id"] == account_id]

    def tickets_for(self, account_id: str) -> list[dict[str, Any]]:
        return [t for t in self.support_tickets if t["account_id"] == account_id]

    def usage_for(self, account_id: str) -> list[dict[str, Any]]:
        return [u for u in self.product_usage if u["account_id"] == account_id]
