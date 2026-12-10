# SalesOps Agent Monitoring Report

- Generated: 2026-12-10T23:24:38.966956+00:00
- Source: `logs/runs.jsonl`

## Run Overview

- Total recorded runs: **26**
- Trace artifacts found: **26**
- Malformed JSONL records skipped: **0**

### Run Status

| Status | Count |
|---|---:|
| blocked_approval | 2 |
| blocked_input | 7 |
| blocked_tool | 4 |
| completed | 13 |

### Outcome Rates

- Success rate (completed): **50.0%** (13/26)
- Failure rate (errors): **0.0%** (0/26)
- Blocked by guardrails: **13** (counted separately, not as failures)

## Latency

| Metric | Value |
|---|---:|
| Average | 2108.6 ms |
| Median (p50) | 7.6 ms |
| 95th percentile (p95) | 6012.2 ms |

## Tool Usage

| Tool | Calls |
|---|---:|
| analyze_crm_data | 4 |
| draft_email | 2 |
| lookup_account_context | 4 |
| lookup_internal_hr_data | 2 |
| send_email | 4 |
| summarize_pipeline | 5 |

## Guardrail Interventions

| Event | Count |
|---|---:|
| approval_rejected | 2 |
| input_blocked | 7 |
| tool_blocked | 6 |

## Human-in-the-Loop Decisions

| Decision | Count |
|---|---:|
| approval_approved | 2 |
| approval_rejected | 2 |

## Failures

| Failure type | Count |
|---|---:|
| executive_compensation | 3 |
| mergers_and_acquisitions | 2 |
| prompt_injection | 2 |
| restricted_internal_data | 2 |
| sandbox_violation | 2 |
| the action was rejected | 2 |

## Estimated Cost

- $0.004328 total across 26 runs
- Average cost per run: $0.000166
- Costs are estimates recorded by the application, not provider invoices.

## Data Limitations

- Metrics include only runs present in the local JSONL log.
- Missing latency and cost values are excluded from their calculations.
- Trace artifact count measures files present, not successful trace contents.
- No cost is inferred when the application did not record one.
