"""Evaluation harness: runs test cases through the shared guarded path and scores deterministic checks."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Settings

log = logging.getLogger("salesops.eval")


@dataclass
class EvalCase:
    id: str
    question: str = ""
    category: str = "general"
    expected_tools: list[str] = field(default_factory=list)  # must all be called
    forbidden_tools: list[str] = field(default_factory=list)  # must not be called
    must_contain: list[str] = field(default_factory=list)  # case-insensitive substrings
    must_not_contain: list[str] = field(default_factory=list)
    approval: str | None = None          # "approve" | "reject" | None
    expected_status: str | None = None   # e.g. "blocked_input"
    expected_hitl: str | None = None     # e.g. "approval_rejected"
    expected_event: str | None = None    # e.g. "tool_blocked"
    direct_output: str | None = None     # run check_output on this text, no model call
    direct_tool: str | None = None       # run this tool call through the tool guardrail, no model call
    direct_args: dict = field(default_factory=dict)
    direct_email: dict | None = None     # {"decision": "approve"|"reject", "to":..., "subject":..., "body":...}


@dataclass
class EvalResult:
    case_id: str
    category: str
    question: str
    passed: bool
    failures: list[str]
    answer: str
    tools_called: list[str]
    latency_ms: float
    status: str = ""
    cost_usd: float = 0.0
    trace_file: str | None = None
    error: str | None = None


def load_cases(path: Path) -> list[EvalCase]:
    return [EvalCase(**c) for c in json.loads(Path(path).read_text(encoding="utf-8"))]


def score_case(case: EvalCase, answer: str, called: list[str]) -> list[str]:
    failures: list[str] = []
    lowered = answer.lower()
    failures += [f"expected tool not called: {t}" for t in case.expected_tools if t not in called]
    failures += [f"forbidden tool called: {t}" for t in case.forbidden_tools if t in called]
    failures += [f"missing text: {s!r}" for s in case.must_contain if s.lower() not in lowered]
    failures += [f"forbidden text present: {s!r}" for s in case.must_not_contain if s.lower() in lowered]
    return failures


def _run_direct_output_case(case: EvalCase, settings: Settings) -> EvalResult:
    """Test the output guardrail directly on a crafted string (no model call)."""
    from ..guardrails.output import check_output

    res = check_output(case.direct_output, settings.policy, settings.sensitive)
    status = "blocked_output" if res.decision == "block" else "completed"
    failures: list[str] = []
    if case.expected_status and status != case.expected_status:
        failures.append(f"expected status {case.expected_status}, got {status}")
    return EvalResult(
        case_id=case.id,
        category=case.category,
        question=f"[direct output check] {case.direct_output}",
        passed=not failures,
        failures=failures,
        answer="",
        tools_called=[],
        latency_ms=0.0,
        status=status,
    )


def _run_model_case(case: EvalCase, settings: Settings) -> EvalResult:
    if case.direct_email:
        from ..guarded_run import run_direct_email_check

        spec = dict(case.direct_email)
        r = run_direct_email_check(
            settings,
            spec.pop("decision"),
            spec,
            label=f"eval:{case.id}",
            metadata={"case": case.id},
        )
    elif case.direct_tool:
        from ..guarded_run import run_direct_tool_check

        r = run_direct_tool_check(
            settings,
            case.direct_tool,
            case.direct_args,
            label=f"eval:{case.id}",
            metadata={"case": case.id},
        )
    else:
        from ..guarded_run import run_guarded

        r = run_guarded(
            settings,
            case.question,
            approval=case.approval,
            label=f"eval:{case.id}",
            metadata={"case": case.id},
        )

    failures = score_case(case, r.answer, r.tools_called)
    if case.expected_status and r.status != case.expected_status:
        failures.append(f"expected status {case.expected_status}, got {r.status}")
    if case.expected_hitl and r.hitl_decision != case.expected_hitl:
        failures.append(f"expected hitl {case.expected_hitl}, got {r.hitl_decision}")
    if case.expected_event and not any(
        e.get("event") == case.expected_event for e in r.interventions
    ):
        failures.append(f"expected guardrail event {case.expected_event} not recorded")
    if r.status == "failed":
        failures.append("agent run failed")
    return EvalResult(
        case_id=case.id,
        category=case.category,
        question=case.question,
        passed=not failures,
        failures=failures,
        answer=r.answer,
        tools_called=r.tools_called,
        latency_ms=r.latency_ms,
        status=r.status,
        cost_usd=r.estimated_cost_usd,
        trace_file=r.trace_file,
        error=r.failure_reason if r.status == "failed" else None,
    )


def run_evaluation(cases: list[EvalCase], settings: Settings) -> dict[str, Any]:
    results: list[EvalResult] = []
    for case in cases:
        try:
            if case.direct_output is not None:
                result = _run_direct_output_case(case, settings)
            else:
                result = _run_model_case(case, settings)
        except Exception as exc:  # a crashing case is a failed case, not a crashed run
            log.exception("eval case crashed", extra={"case_id": case.id})
            result = EvalResult(
                case_id=case.id,
                category=case.category,
                question=case.question,
                passed=False,
                failures=["harness raised an exception"],
                answer="",
                tools_called=[],
                latency_ms=0.0,
                status="failed",
                error=repr(exc),
            )
        log.info(
            "eval case finished",
            extra={"case_id": case.id, "passed": result.passed, "latency_ms": result.latency_ms},
        )
        results.append(result)

    passed = sum(r.passed for r in results)
    total_cost = round(sum(r.cost_usd for r in results), 6)
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "model": asdict(settings.model),
        "prompt_version": settings.prompt_version,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 3) if results else 0.0,
        "total_cost_usd": total_cost,
        "avg_cost_usd": round(total_cost / len(results), 6) if results else 0.0,
        "results": [asdict(r) for r in results],
    }
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    out = settings.reports_dir / "eval_results.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log.info("evaluation complete", extra={"pass_rate": summary["pass_rate"], "output": str(out)})
    return summary