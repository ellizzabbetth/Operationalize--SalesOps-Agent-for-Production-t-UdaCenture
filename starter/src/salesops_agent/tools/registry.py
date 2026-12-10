"""Build the agent's tools from the versioned YAML registry."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import yaml

from ..approval import ApprovalGate
from ..config import Settings
from ..data_access import CRMDataStore
from ..errors import ConfigError
from .analysis import make_analysis_tool
from .crm import make_crm_tools
from .email import make_draft_tool, make_send_tool
from .restricted import make_restricted_tools


VALID_RISKS = {"low", "medium", "high"}
VALID_DATA_ACCESS = {
    "approved_crm",
    "restricted_hr",
    "restricted_financial",
    "outbound_customer",
}


def _build_implementations(
    settings: Settings,
    store: CRMDataStore,
) -> dict[str, Callable]:
    """Create Python tools and index them by implementation path."""

    implementations: dict[str, Callable] = {}

    factories = {
        "crm": make_crm_tools(store),
        "email": [
            make_draft_tool(store),
            make_send_tool(settings.email_outbox_path),
        ],
        "internal": make_restricted_tools(store),
        "analysis": [make_analysis_tool(store)],
    }

    for module, tools in factories.items():
        for tool in tools:
            key = f"{module}.{tool.__name__}"
            if key in implementations:
                raise ConfigError(f"Duplicate tool implementation: {key}")
            implementations[key] = tool

    return implementations


def load_tool_registry(path) -> list[dict[str, Any]]:
    """Load and validate the YAML tool registry."""

    if not path.is_file():
        raise ConfigError(f"Tool registry not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    if not isinstance(raw, dict) or "tools" not in raw:
        raise ConfigError("tools.yaml must contain a top-level 'tools' list")

    version = raw.get("registry_version")
    if not isinstance(version, int) or version < 1:
        raise ConfigError("tools.yaml has an invalid registry_version")

    entries = raw["tools"]
    if not isinstance(entries, list):
        raise ConfigError("tools.yaml 'tools' must be a list")

    names = set()

    for entry in entries:
        if not isinstance(entry, dict):
            raise ConfigError("Every tool registry entry must be a mapping")

        name = entry.get("name")
        implementation = entry.get("implementation")

        if not name or not implementation:
            raise ConfigError("Every tool needs a name and implementation")

        if name in names:
            raise ConfigError(f"Duplicate tool name in tools.yaml: {name}")
        names.add(name)

        if entry.get("risk") not in VALID_RISKS:
            raise ConfigError(f"Tool {name} has an invalid risk level")

        if entry.get("data_access") not in VALID_DATA_ACCESS:
            raise ConfigError(f"Tool {name} has an invalid data_access value")

    return entries


def tool_groups(
    settings: Settings,
    store: CRMDataStore,
    approval_gate: ApprovalGate | None = None,
) -> dict[str, list[Callable]]:
    """Retain the grouped interface, applying safety switches and risk gates."""

    implementations = _build_implementations(settings, store)
    registry = load_tool_registry(settings.path("tool_registry"))
    risk_by_name = {entry["name"]: entry["risk"] for entry in registry}
    denied = settings.policy.denied_data_access if settings.policy else {}

    def protected(name: str, implementation: str) -> Callable:
        tool = implementations[implementation]
        if risk_by_name.get(name) == "high":
            gate = approval_gate or ApprovalGate()
            return gate.wrap(name, tool)
        return tool

    restricted = []
    if settings.enable_restricted_tools:
        if not denied.get("restricted_hr"):
            restricted.append(
                protected("lookup_internal_hr_data", "internal.lookup_internal_hr_data")
            )
        if not denied.get("restricted_financial"):
            restricted.append(
                protected(
                    "lookup_internal_financial_data",
                    "internal.lookup_internal_financial_data",
                )
            )

    return {
        "crm": [
            implementations[f"crm.{name}"]
            for name in (
                "lookup_account",
                "lookup_account_context",
                "list_open_opportunities",
                "summarize_pipeline",
            )
        ],
        "email_draft": [implementations["email.draft_email"]],
        "email_send": (
            [protected("send_email", "email.send_email")]
            if settings.enable_email_send
            else []
        ),
        "restricted": restricted,
        "analysis": [implementations["analysis.analyze_crm_data"]],
    }



def build_tools(
    settings: Settings,
    store: CRMDataStore | None = None,
    approval_gate: ApprovalGate | None = None,
) -> list[Callable]:
    """Build tools in YAML order, applying safety switches and risk gates."""

    store = store or CRMDataStore(settings.data_dir)
    registry = load_tool_registry(settings.path("tool_registry"))
    implementations = _build_implementations(settings, store)

    tools = []

    for entry in registry:
        name = entry["name"]
        implementation = entry["implementation"]

        if implementation not in implementations:
            raise ConfigError(
                f"Tool '{name}' references missing Python implementation "
                f"'{implementation}'"
            )

        tool = implementations[implementation]
        denied = settings.policy.denied_data_access if settings.policy else {}
        if denied.get(entry["data_access"]):
            continue
        if tool.__name__ != name:
            raise ConfigError(
                f"Registry name '{name}' does not match implementation "
                f"function name '{tool.__name__}'"
            )

        if entry["data_access"] == "outbound_customer":
            if not settings.enable_email_send:
                continue

        if entry["data_access"] in {"restricted_hr", "restricted_financial"}:
            if not settings.enable_restricted_tools:
                continue

        if entry["risk"] == "high":
            gate = approval_gate or ApprovalGate()
            tool = gate.wrap(name, tool)

        tools.append(tool)

    return tools