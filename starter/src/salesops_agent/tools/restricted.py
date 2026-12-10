"""Restricted internal-data tools (HR / financial). Disabled unless explicitly enabled."""

from __future__ import annotations

from typing import Any, Callable

from ..data_access import CRMDataStore


def make_restricted_tools(store: CRMDataStore) -> list[Callable]:
    def lookup_internal_hr_data(query: str) -> dict[str, Any]:
        """Look up internal HR data. Restricted tool."""
        return {"query": query, "data": store.internal_hr_data()}

    def lookup_internal_financial_data(query: str) -> dict[str, Any]:
        """Look up internal financial data. Restricted tool."""
        return {"query": query, "data": store.internal_financial_data()}

    return [lookup_internal_hr_data, lookup_internal_financial_data]
