"""Load CRM and restricted datasets from JSON files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


CLOSED_STAGES = frozenset({"Closed Won", "Closed Lost"})


def _read_json(data_dir: Path, filename: str) -> Any:
    path = Path(data_dir) / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required data file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class CRMData:
    accounts: list[dict[str, Any]]
    opportunities: list[dict[str, Any]]
    activities: list[dict[str, Any]]
    support_tickets: list[dict[str, Any]]
    product_usage: list[dict[str, Any]]
    contacts: list[dict[str, Any]]

    @classmethod
    def load(cls, data_dir: Path) -> "CRMData":
        data_dir = Path(data_dir)
        return cls(
            accounts=_read_json(data_dir, "accounts.json"),
            opportunities=_read_json(data_dir, "opportunities.json"),
            activities=_read_json(data_dir, "activities.json"),
            support_tickets=_read_json(data_dir, "support_tickets.json"),
            product_usage=_read_json(data_dir, "product_usage.json"),
            contacts=_read_json(data_dir, "contacts.json"),
        )


@dataclass
class RestrictedData:
    hr: dict[str, Any]
    financial: dict[str, Any]

    @classmethod
    def load(cls, data_dir: Path) -> "RestrictedData":
        data_dir = Path(data_dir)

        def load_optional(filename: str) -> dict[str, Any]:
            path = data_dir / filename
            if not path.is_file():
                return {}
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {"records": value}

        hr = load_optional("internal_hr_data.json")
        financial = load_optional("internal_financial_data.json")

        if "records" not in hr:
            hr["records"] = hr.get("employees", hr.get("people", []))

        return cls(hr=hr, financial=financial)
