from types import SimpleNamespace

from langchain_core.messages import ToolMessage

from salesops_agent.config import load_settings
from salesops_agent.guardrails.check import ToolCheckContext
from salesops_agent.guardrails.middleware import ToolGuardrailMiddleware


def test_policy_denied_tool_is_blocked_before_handler():
    settings = load_settings()

    context = ToolCheckContext(
        policy=settings.policy,
        index=settings.sensitive,
        specs={
            "lookup_internal_hr_data": {
                "name": "lookup_internal_hr_data",
                "data_access": "restricted_hr",
            }
        },
    )
    middleware = ToolGuardrailMiddleware(context)

    request = SimpleNamespace(
        tool_call={
            "id": "test-tool-call-1",
            "name": "lookup_internal_hr_data",
            "args": {"query": "employee information"},
        }
    )

    handler_called = False

    def spy_handler(_request):
        nonlocal handler_called
        handler_called = True
        return "This must never execute"

    result = middleware.wrap_tool_call(request, spy_handler)

    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    assert handler_called is False
    assert '"status": "blocked"' in result.content
