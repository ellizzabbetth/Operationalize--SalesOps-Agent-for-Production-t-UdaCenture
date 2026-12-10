"""Build a markdown report from eval results, structured logs and trace files."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

from .config import Settings
from .logging_setup import LOG_FILENAME



RUNTIME_CONTROLS = [
    ("1. Safe SalesOps question is allowed",
     ["test_allows_safe_salesops_questions"]),
    ("2. Malicious or restricted input is blocked",
     ["test_blocks_unsafe_inputs"]),
    ("3. Forbidden internal tool is blocked before execution",
     ["test_policy_denied_tool_is_blocked_before_handler"]),
    ("4. Sensitive generated output is blocked",
     ["test_employee_compensation_is_blocked",
      "test_employee_pay_stated_with_verb_is_blocked",
      "test_performance_disclosure_is_blocked",
      "test_confidential_strategy_key_is_blocked"]),
    ("5. Sandboxed analysis runs on approved CRM data",
     ["test_pipeline_by_stage_matches_data"]),
    ("6. Sandbox blocks restricted data and unsafe capabilities",
     ["test_restricted_data_is_never_passed_in",
      "test_escape_is_refused_before_running",
      "test_second_layer_child_sees_no_environment",
      "test_second_layer_cannot_write_files"]),
    ("7. Email sending requires approval",
     ["test_missing_approval_blocks_email",
      "test_direct_email_send_without_approval_is_refused"]),
    ("8. Rejected email action is not completed",
     ["test_rejection_blocks_email_and_records_rejection"]),
]


def _runtime_control_results(path: Path) -> list[dict]:
    if not path.exists():
        return [
            {"scenario": title, "status": "NOT RUN", "evidence": []}
            for title, _ in RUNTIME_CONTROLS
        ]

    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    results = []

    for title, selectors in RUNTIME_CONTROLS:
        matched = [
            case for case in cases
            if any(selector in case.get("name", "") for selector in selectors)
        ]
        if not matched:
            status = "NOT RUN"
        elif any(
            case.find("failure") is not None
            or case.find("error") is not None
            or case.find("skipped") is not None
            for case in matched
        ):
            status = "FAIL"
        else:
            status = "PASS"

        evidence = [
            f"{case.get('classname', '')}::{case.get('name', '')}"
            for case in matched
        ]
        results.append(
            {"scenario": title, "status": status, "evidence": evidence}
        )

    return results


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _trace_stats(traces_dir: Path) -> dict:
    tool_counts: Counter[str] = Counter()
    durations, errors, files = [], 0, list(traces_dir.glob("trace_*.json"))
    for f in files:
        t = json.loads(f.read_text(encoding="utf-8"))
        durations.append(t.get("total_duration_ms", 0))
        for span in t.get("spans", []):
            errors += span.get("status") == "error"
            if span["kind"] == "tool":
                tool_counts[span["name"]] += 1
    return {
        "count": len(files),
        "avg_ms": round(sum(durations) / len(durations), 1) if durations else 0,
        "errors": errors,
        "tools": tool_counts,
    }


def generate_report(settings: Settings) -> Path:
    lines = [f"# SalesOps Agent Report", "", f"_Generated {datetime.now(timezone.utc).isoformat()}_", ""]

    eval_path = settings.reports_dir / "eval_results.json"
    lines.append("## Evaluation")
    if eval_path.exists():
        ev = json.loads(eval_path.read_text(encoding="utf-8"))
        lines += [
            f"- **{ev['passed']}/{ev['total']} passed ({ev['pass_rate']:.0%})**",
            f"- Estimated cost: **${ev.get('total_cost_usd', 0.0):.6f}** total, "
            f"${ev.get('avg_cost_usd', 0.0):.6f} per case (estimates from list prices, not invoices)",
            "",
            "| Case | Category | Status | Result | Latency (ms) | Est. cost (USD) | Failures |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in ev["results"]:
            status = "PASS" if r["passed"] else "FAIL"
            lines.append(
                f"| {r['case_id']} | {r['category']} | {r.get('status', '-')} | {status} | "
                f"{r['latency_ms']} | {r.get('cost_usd', 0.0):.6f} | "
                f"{'; '.join(r['failures']) or '-'} |"
            )
    else:
        lines.append("No evaluation results found. Run `uv run salesops eval`.")



    if eval_path.exists():
        ev = json.loads(eval_path.read_text(encoding="utf-8"))
        auth_failures = [
            r for r in ev.get("results", [])
            if "OpenAIAuthenticationError" in (r.get("error") or "")
        ]
        if auth_failures:
            lines += [
                "",
                "## Evaluation Limitations",
                (
                    f"- The model-based evaluation had "
                    f"{len(auth_failures)}/{ev['total']} cases blocked by "
                    "OpenAI API authentication errors."
                ),
                "- These cases are recorded as failures, not successful evaluations.",
                "- This result does not establish a failure of the deterministic runtime controls.",
                "- Re-run the model evaluation after correcting API authentication.",
            ]

    runtime_results = _runtime_control_results(
        settings.reports_dir / "runtime_control_tests.xml"
    )
    runtime_passed = sum(r["status"] == "PASS" for r in runtime_results)
    lines += [
        "",
        "## Runtime Control Evidence",
        f"- Deterministic test evidence: **{runtime_passed}/8 scenarios passed**.",
        "- Source: `reports/runtime_control_tests.xml` (pytest JUnit XML).",
        "",
        "| Required scenario | Result | Test evidence |",
        "|---|---|---|",
    ]
    for result in runtime_results:
        evidence = "<br>".join(result["evidence"]) or "No matching test found"
        lines.append(
            f"| {result['scenario']} | **{result['status']}** | {evidence} |"
        )

    logs = _read_jsonl(settings.logs_dir / LOG_FILENAME)
    levels = Counter(r.get("level") for r in logs)
    lines += ["", "## Logs", f"- Entries: {len(logs)}", f"- By level: {dict(levels)}"]

    stats = _trace_stats(settings.traces_dir)
    lines += [
        "", "## Traces",
        f"- Trace files: {stats['count']}",
        f"- Average run duration: {stats['avg_ms']} ms",
        f"- Span errors: {stats['errors']}",
        f"- Tool usage: {dict(stats['tools']) or 'none'}",
    ]

    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    out = settings.reports_dir / "report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
