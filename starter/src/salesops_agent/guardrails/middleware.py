"""LangChain middleware that checks tool calls before execution."""

from __future__ import annotations

from typing import Any, Callable

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

from salesops_agent.guardrails.check import (
    ToolCheckContext,
    blocked_tool_content,
    check_tool_call,
)


class ToolGuardrailMiddleware(AgentMiddleware):
    """Prevent disallowed tool calls from reaching their handlers."""

    def __init__(self, context: ToolCheckContext, event_recorder=None):
        self.context = context
        self.event_recorder = event_recorder

    def wrap_tool_call(
        self,
        request: Any,
        handler: Callable,
    ) -> Any:
        tool_call = request.tool_call
        name = tool_call["name"]
        args = tool_call.get("args", {})

        decision = check_tool_call(name, args, self.context)

        if decision.blocked:
            if self.event_recorder is not None:
                self.event_recorder(
                    "tool_blocked",
                    tool=name,
                    reason=decision.reason,
                    policy=decision.policy,
                    detail=decision.detail,
                )
            return ToolMessage(
                content=blocked_tool_content(decision),
                tool_call_id=tool_call["id"],
                status="error",
            )

        # The handler is called only after the guardrail allows the call.
        return handler(request)
