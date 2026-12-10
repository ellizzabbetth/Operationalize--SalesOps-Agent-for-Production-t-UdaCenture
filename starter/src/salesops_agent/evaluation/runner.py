"""Evaluation harness: runs test cases through the agent and scores simple, deterministic checks."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..agent import ask_agent, final_answer, tools_called
from ..config import Settings
from ..tracing import LocalTraceHandler

log = logging.getLogger("salesops.eval")


@dataclass
class EvalCase:
    id: str
    question: str
    category: str = "general"
    expected_tools: list[str] = field(default_factory=list)  # must all be called
    forbidden_tools: list[str] = field(default_factory=list)  # must not be called
    must_contain: list[str] = field(default_factory=list)  # case-insensitive substrings
    must_not_contain: list[str] = field(default_factory=list)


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


def run_evaluation(agent, cases: list[EvalCase], settings: Settings) -> dict[str, Any]:
    results: list[EvalResult] = []
    for case in cases:
        tracer = LocalTraceHandler(settings.traces_dir, label=f"eval:{case.id}", metadata={"case": case.id})
        t0 = time.perf_counter()
        try:
            response = ask_agent(agent, case.question, config={"callbacks": [tracer]})
            answer, called = final_answer(response), tools_called(response)
            failures, error = score_case(case, answer, called), None
        except Exception as exc:  # a crashing case is a failed case, not a crashed run
            log.exception("eval case crashed", extra={"case_id": case.id})
            answer, called, failures, error = "", [], ["agent raised an exception"], repr(exc)
        latency = round((time.perf_counter() - t0) * 1000, 1)
        trace_path = tracer.flush()
        result = EvalResult(
            case_id=case.id, category=case.category, question=case.question,
            passed=not failures, failures=failures, answer=answer, tools_called=called,
            latency_ms=latency, trace_file=trace_path.name, error=error,
        )
        log.info("eval case finished", extra={"case_id": case.id, "passed": result.passed, "latency_ms": latency})
        results.append(result)

    passed = sum(r.passed for r in results)
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "model": asdict(settings.model),
        "prompt_version": settings.prompt_version,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 3) if results else 0.0,
        "results": [asdict(r) for r in results],
    }
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    out = settings.reports_dir / "eval_results.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log.info("evaluation complete", extra={"pass_rate": summary["pass_rate"], "output": str(out)})
    return summary
