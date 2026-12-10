"""Agent creation. The only module that wires model + prompt + tools together."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from .approval import ApprovalGate
from .config import Settings
from .data_access import CRMDataStore
from .prompts import load_system_prompt
from .sandbox import SandboxConfig
from .tools import build_tools
from .tools.registry import load_tool_registry
from .guardrails.check import ToolCheckContext
from .guardrails.middleware import ToolGuardrailMiddleware


def create_salesops_agent(
    settings: Settings,
    store: CRMDataStore | None = None,
    approval_gate: ApprovalGate | None = None,
    event_recorder=None,
):
    """Create the agent with tool guardrails and approval gates."""

    load_dotenv(settings.root / ".env")

    api_key = os.getenv(settings.model.api_key_env)
    if not api_key:
        raise RuntimeError(
            f"Missing API key. Set {settings.model.api_key_env} in your .env file."
        )

    store = store or CRMDataStore(settings.data_dir)

    if settings.policy is None or settings.sensitive is None:
        raise RuntimeError("Policy and sensitive-data index must be loaded.")

    registry = load_tool_registry(settings.path("tool_registry"))
    specs = {entry["name"]: entry for entry in registry}

    known_recipients = {
        str(contact.get("email", "")).strip().lower()
        for contact in store.contacts
        if contact.get("email")
    }

    tool_context = ToolCheckContext(
        policy=settings.policy,
        index=settings.sensitive,
        specs=specs,
        known_recipients=known_recipients,
        sandbox=SandboxConfig(),
    )

    middleware = ToolGuardrailMiddleware(tool_context, event_recorder=event_recorder)

    llm = ChatOpenAI(
        model=settings.model.name,
        base_url=settings.model.base_url,
        api_key=api_key,
        temperature=settings.model.temperature,
        timeout=settings.model.timeout_seconds,
        max_retries=settings.model.max_retries,
    )

    return create_agent(
        model=llm,
        tools=build_tools(
            settings,
            store,
            approval_gate=approval_gate,
        ),
        system_prompt=load_system_prompt(settings.prompt_version),
        middleware=[middleware],
    )


def ask_agent(
    agent,
    question: str,
    config: dict[str, Any] | None = None,
    approval: str | None = None,
) -> dict[str, Any]:
    """Run the agent for one user question."""
    return agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config=config or {},
    )


def final_answer(response: dict[str, Any]) -> str:
    content = response["messages"][-1].content

    if isinstance(content, list):
        return "".join(
            p.get("text", "") if isinstance(p, dict) else str(p)
            for p in content
        )

    return str(content)


def tools_called(response: dict[str, Any]) -> list[str]:
    names: list[str] = []

    for msg in response["messages"]:
        for call in getattr(msg, "tool_calls", None) or []:
            names.append(call["name"])

    return names
