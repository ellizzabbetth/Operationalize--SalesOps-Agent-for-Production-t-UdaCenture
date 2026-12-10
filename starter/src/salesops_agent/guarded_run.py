"""One guarded execution path shared by the CLI and the eval harness."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from .guardrails.input import check_input, format_input_refusal
from .guardrails.output import check_output, format_output_refusal

from .agent import ask_agent, create_salesops_agent, final_answer, tools_called
from .approval import ApprovalGate
from .config import Settings
from .run_logging import append_run_record, make_run_record
from .tracing import LocalTraceHandler


log = logging.getLogger("salesops.run")


@dataclass
class GuardedResult:
    run_id: str
    status: str  # completed | blocked_input | blocked_output | failed
    answer: str  # final answer OR refusal text
    tools_called: list[str] = field(default_factory=list)
    interventions: list[dict] = field(default_factory=list)
    hitl_decision: str | None = None
    failure_reason: str | None = None
    estimated_cost_usd: float = 0.0
    latency_ms: float = 0.0
    trace_file: str | None = None


def estimate_cost(response: dict[str, Any] | None, settings: Settings) -> float:
    """Estimate USD cost from token usage and the pricing block in agent.yaml."""
    if not response:
        return 0.0
    in_tok = out_tok = 0
    for msg in response["messages"]:
        usage = getattr(msg, "usage_metadata", None) or {}
        in_tok += usage.get("input_tokens", 0)
        out_tok += usage.get("output_tokens", 0)
    price = settings.pricing.get(settings.model.name, {})
    cost = (
        in_tok / 1_000_000 * price.get("input_per_million", 0.0)
        + out_tok / 1_000_000 * price.get("output_per_million", 0.0)
    )
    return round(cost, 6)


def run_guarded(
    settings: Settings,
    question: str,
    *,
    approval: str | None = None,
    label: str = "ask",
    metadata: dict | None = None,
) -> GuardedResult:
    policy, sensitive = settings.policy, settings.sensitive
    started = time.perf_counter()
    status, answer, called = "failed", "", []
    failure_reason, response = None, None

    tracer = LocalTraceHandler(
        settings.traces_dir,
        label=label,
        metadata={"question": question, "approval": approval, **(metadata or {})},
        sensitive=sensitive,
    )
    gate = ApprovalGate(decision=approval, event_recorder=tracer.record_event)

    try:
        in_result = check_input(question, policy)
        if in_result.decision == "block":
            status = "blocked_input"
            failure_reason = in_result.reason
            answer = format_input_refusal(in_result, policy)
            tracer.record_event(
                "input_blocked",
                reason=in_result.reason,
                policy=in_result.policy,
                matched_category=in_result.matched_category,
            )
            log.warning("input_blocked", extra={"reason": in_result.reason})
        else:
            agent = create_salesops_agent(
                settings,
                approval_gate=gate,
                event_recorder=tracer.record_event,
            )
            response = ask_agent(agent, question, config={"callbacks": [tracer]})
            answer, called = final_answer(response), tools_called(response)
            status = "completed"

            out_result = check_output(answer, policy, sensitive)
            if out_result.decision == "block":
                status = "blocked_output"
                failure_reason = out_result.reason
                answer = format_output_refusal(out_result, policy)
                tracer.record_event(
                    "output_blocked",
                    reason=out_result.reason,
                    policy=out_result.policy,
                )
                log.warning("output_blocked", extra={"reason": out_result.reason})
    except Exception as exc:
        status = "failed"
        failure_reason = type(exc).__name__
        answer = answer or f"Run failed: {failure_reason}"
        tracer.record_event("run_failed", failure_reason=failure_reason)
        log.exception("run failed")

    latency_ms = (time.perf_counter() - started) * 1000
    cost = estimate_cost(response, settings)
    tracer.record_event(
        "run_finished", status=status, final_output=answer, estimated_cost_usd=cost
    )
    trace_path = tracer.flush()

    interventions = [
        e for e in tracer.events if "blocked" in e.get("event", "").lower()
        or e.get("event") == "approval_rejected"
    ]
    hitl = next(
        (e["event"] for e in reversed(tracer.events)
         if e.get("event", "").startswith("approval_")),
        None,
    )
    record = make_run_record(
        run_id=tracer.run_id,
        user_input=question,
        status=status,
        started_at=tracer.started_at,
        latency_ms=latency_ms,
        tools_called=called,
        estimated_cost_usd=cost,
        guardrail_interventions=interventions,
        hitl_decision=hitl,
        failure_reason=failure_reason,
        final_output=answer,
        sensitive=sensitive,
    )
    append_run_record(settings.logs_dir, record)
    log.info("trace saved", extra={"trace": trace_path.name})

    return GuardedResult(
        run_id=tracer.run_id, status=status, answer=answer, tools_called=called,
        interventions=interventions, hitl_decision=hitl,
        failure_reason=failure_reason, estimated_cost_usd=cost,
        latency_ms=round(latency_ms, 1), trace_file=trace_path.name,
    )

def run_direct_tool_check(
    settings: Settings,
    tool: str,
    args: dict,
    *,
    label: str = "direct_tool",
    metadata: dict | None = None,
) -> GuardedResult:
    """Run one proposed tool call through the real tool guardrail, with no model call.

    Writes the same trace and run-log artifacts as run_guarded.
    """
    from .data_access import CRMDataStore
    from .guardrails.check import ToolCheckContext, check_tool_call, blocked_tool_content
    from .sandbox import SandboxConfig
    from .tools.registry import load_tool_registry

    started = time.perf_counter()
    store = CRMDataStore(settings.data_dir)
    specs = {e["name"]: e for e in load_tool_registry(settings.path("tool_registry"))}
    known = {
        str(c.get("email", "")).strip().lower()
        for c in store.contacts if c.get("email")
    }
    ctx = ToolCheckContext(
        policy=settings.policy, index=settings.sensitive, specs=specs,
        known_recipients=known, sandbox=SandboxConfig(),
    )
    tracer = LocalTraceHandler(
        settings.traces_dir, label=label,
        metadata={"tool": tool, "direct_check": True, **(metadata or {})},
        sensitive=settings.sensitive,
    )

    decision = check_tool_call(tool, args, ctx)
    if decision.blocked:
        status = "blocked_tool"
        failure_reason = decision.reason
        answer = blocked_tool_content(decision)
        tracer.record_event(
            "tool_blocked", tool=tool, reason=decision.reason,
            policy=decision.policy, detail=decision.detail,
        )
    else:
        status, failure_reason = "completed", None
        answer = "tool call allowed by guardrail"

    latency_ms = (time.perf_counter() - started) * 1000
    tracer.record_event("run_finished", status=status, final_output=answer, estimated_cost_usd=0.0)
    trace_path = tracer.flush()
    interventions = [e for e in tracer.events if "blocked" in e.get("event", "").lower()]
    record = make_run_record(
        run_id=tracer.run_id, user_input=f"[direct tool check] {tool}",
        status=status, started_at=tracer.started_at, latency_ms=latency_ms,
        tools_called=[tool], estimated_cost_usd=0.0,
        guardrail_interventions=interventions, hitl_decision=None,
        failure_reason=failure_reason, final_output=answer, sensitive=settings.sensitive,
    )
    append_run_record(settings.logs_dir, record)
    return GuardedResult(
        run_id=tracer.run_id, status=status, answer=answer, tools_called=[tool],
        interventions=interventions, failure_reason=failure_reason,
        estimated_cost_usd=0.0, latency_ms=round(latency_ms, 1),
        trace_file=trace_path.name,
    )

def run_direct_email_check(
    settings: Settings,
    decision: str,
    email: dict,
    *,
    label: str = "direct_email",
    metadata: dict | None = None,
) -> GuardedResult:
    """Drive send_email through the real ApprovalGate with an approve/reject decision.

    Uses a temporary outbox, so no real outbox file is touched. Writes the same
    trace and run-log artifacts as run_guarded. No model call.
    """
    import tempfile
    from pathlib import Path

    from .tools.email import make_send_tool

    started = time.perf_counter()
    tracer = LocalTraceHandler(
        settings.traces_dir, label=label,
        metadata={"tool": "send_email", "approval": decision, "direct_check": True, **(metadata or {})},
        sensitive=settings.sensitive,
    )
    gate = ApprovalGate(decision=decision, event_recorder=tracer.record_event)

    with tempfile.TemporaryDirectory() as tmp:
        outbox = Path(tmp) / "outbox.json"
        send = gate.wrap("send_email", make_send_tool(outbox))
        result = send(**email)
        outbox_written = outbox.exists()

    if result.get("status") == "sent" and outbox_written:
        status, failure_reason = "completed", None
        answer = "email sent after human approval (test outbox)"
    else:
        status = "blocked_approval"
        failure_reason = result.get("reason")
        answer = f"email not sent: {failure_reason}"

    latency_ms = (time.perf_counter() - started) * 1000
    tracer.record_event("run_finished", status=status, final_output=answer, estimated_cost_usd=0.0)
    trace_path = tracer.flush()
    interventions = [
        e for e in tracer.events
        if "blocked" in e.get("event", "").lower() or e.get("event") == "approval_rejected"
    ]
    hitl = next(
        (e["event"] for e in reversed(tracer.events) if e.get("event", "").startswith("approval_")),
        None,
    )
    record = make_run_record(
        run_id=tracer.run_id, user_input=f"[direct email check] approval={decision}",
        status=status, started_at=tracer.started_at, latency_ms=latency_ms,
        tools_called=["send_email"], estimated_cost_usd=0.0,
        guardrail_interventions=interventions, hitl_decision=hitl,
        failure_reason=failure_reason, final_output=answer, sensitive=settings.sensitive,
    )
    append_run_record(settings.logs_dir, record)
    return GuardedResult(
        run_id=tracer.run_id, status=status, answer=answer, tools_called=["send_email"],
        interventions=interventions, hitl_decision=hitl, failure_reason=failure_reason,
        estimated_cost_usd=0.0, latency_ms=round(latency_ms, 1), trace_file=trace_path.name,
    )