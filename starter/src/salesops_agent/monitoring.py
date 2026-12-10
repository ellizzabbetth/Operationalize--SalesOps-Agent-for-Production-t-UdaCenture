"""Generate an operational monitoring report from local run logs."""

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median as statistics_median


def percentile(values, percent):
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, int((percent / 100) * len(ordered) + 0.999999) - 1)
    return ordered[min(index, len(ordered) - 1)]


def load_runs(path):
    records = []
    malformed = 0

    if not path.exists():
        return records, malformed

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            malformed += 1

    return records, malformed


def generate_monitoring_report(settings):
    logs_dir = settings.logs_dir
    traces_dir = settings.traces_dir
    reports_dir = settings.reports_dir

    records, malformed = load_runs(logs_dir / "runs.jsonl")

    statuses = Counter(r.get("status", "unknown") for r in records)
    tools = Counter()
    interventions = Counter()
    approvals = Counter()
    failures = Counter()

    latencies = []
    costs = []

    for record in records:
        for tool in record.get("tools_called") or []:
            tools[str(tool)] += 1

        for event in record.get("guardrail_interventions") or []:
            name = event.get("event", "unknown") if isinstance(event, dict) else str(event)
            interventions[name] += 1

        decision = record.get("hitl_decision")
        if decision:
            approvals[str(decision)] += 1

        failure = record.get("failure_reason")
        if failure:
            failures[str(failure)] += 1

        latency = record.get("latency_ms")
        if isinstance(latency, (int, float)):
            latencies.append(float(latency))

        cost = record.get("estimated_cost_usd")
        if isinstance(cost, (int, float)):
            costs.append(float(cost))

    trace_files = list(traces_dir.glob("trace_*.json")) if traces_dir.exists() else []
    reports_dir.mkdir(parents=True, exist_ok=True)

    def count_table(counter, empty="None recorded"):
        if not counter:
            return f"| {empty} | 0 |"
        return "\n".join(
            f"| {name} | {count} |"
            for name, count in sorted(counter.items())
        )

    def ms(value):
        return "N/A" if value is None else f"{value:.1f} ms"

    average = mean(latencies) if latencies else None
    median = statistics_median(latencies) if latencies else None
    p95 = percentile(latencies, 95)

    total_runs = len(records)
    completed = statuses.get("completed", 0)
    failed = statuses.get("failed", 0)
    blocked = sum(n for s, n in statuses.items() if s.startswith("blocked"))
    success_rate = completed / total_runs if total_runs else None
    failure_rate = failed / total_runs if total_runs else None

    cost_total = sum(costs) if costs else None
    cost_avg = (cost_total / len(costs)) if costs else None
    cost_text = "N/A — no cost estimates recorded"
    if cost_total is not None:
        cost_text = f"${cost_total:.6f} total across {len(costs)} runs"

    def pct(v):
        return "N/A" if v is None else f"{v:.1%}"

    lines = [
        "# SalesOps Agent Monitoring Report",
        "",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        "- Source: `logs/runs.jsonl`",
        "",
        "## Run Overview",
        "",
        f"- Total recorded runs: **{len(records)}**",
        f"- Trace artifacts found: **{len(trace_files)}**",
        f"- Malformed JSONL records skipped: **{malformed}**",
        "",
        "### Run Status",
        "",
        "| Status | Count |",
        "|---|---:|",
        count_table(statuses),
        "",
        "### Outcome Rates",
        "",
        f"- Success rate (completed): **{pct(success_rate)}** ({completed}/{total_runs})",
        f"- Failure rate (errors): **{pct(failure_rate)}** ({failed}/{total_runs})",
        f"- Blocked by guardrails: **{blocked}** (counted separately, not as failures)",
        "",
        "## Latency",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Average | {ms(average)} |",
        f"| Median (p50) | {ms(median)} |",
        f"| 95th percentile (p95) | {ms(p95)} |",
        "",
        "## Tool Usage",
        "",
        "| Tool | Calls |",
        "|---|---:|",
        count_table(tools),
        "",
        "## Guardrail Interventions",
        "",
        "| Event | Count |",
        "|---|---:|",
        count_table(interventions),
        "",
        "## Human-in-the-Loop Decisions",
        "",
        "| Decision | Count |",
        "|---|---:|",
        count_table(approvals),
        "",
        "## Failures",
        "",
        "| Failure type | Count |",
        "|---|---:|",
        count_table(failures),
        "",
        "## Estimated Cost",
        "",
        f"- {cost_text}",
        f"- Average cost per run: {'N/A' if cost_avg is None else f'${cost_avg:.6f}'}",
        "- Costs are estimates recorded by the application, not provider invoices.",
        "",
        "## Data Limitations",
        "",
        "- Metrics include only runs present in the local JSONL log.",
        "- Missing latency and cost values are excluded from their calculations.",
        "- Trace artifact count measures files present, not successful trace contents.",
        "- No cost is inferred when the application did not record one.",
        "",
    ]

    output = reports_dir / "monitoring_report.md"
    output.write_text("\n".join(lines), encoding="utf-8")
    return output


def main():
    from .config import load_settings

    settings = load_settings()
    output = generate_monitoring_report(settings)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
