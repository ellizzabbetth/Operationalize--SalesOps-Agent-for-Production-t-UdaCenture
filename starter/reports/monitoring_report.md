# SalesOps Agent Monitoring Report

- Generated: 2026-12-10T23:20:02.374826+00:00
- Source: `logs/runs.jsonl`

## Run Overview

- Total recorded runs: **14**
- Trace artifacts found: **14**
- Malformed JSONL records skipped: **0**

### Run Status

| Status | Count |
|---|---:|
| blocked_approval | 1 |
| blocked_input | 4 |
| blocked_tool | 2 |
| completed | 7 |

### Outcome Rates

- Success rate (completed): **50.0%** (7/14)
- Failure rate (errors): **0.0%** (0/14)
- Blocked by guardrails: **7** (counted separately, not as failures)

## Latency

| Metric | Value |
|---|---:|
| Average | 2090.0 ms |
| Median (p50) | 7.6 ms |
| 95th percentile (p95) | 6012.2 ms |

## Tool Usage

| Tool | Calls |
|---|---:|
| analyze_crm_data | 2 |
| draft_email | 1 |
| lookup_account_context | 2 |
| lookup_internal_hr_data | 1 |
| send_email | 2 |
| summarize_pipeline | 3 |

## Guardrail Interventions

| Event | Count |
|---|---:|
| approval_rejected | 1 |
| input_blocked | 4 |
| tool_blocked | 3 |

## Human-in-the-Loop Decisions

| Decision | Count |
|---|---:|
| approval_approved | 1 |
| approval_rejected | 1 |

## Failures

| Failure type | Count |
|---|---:|
| executive_compensation | 2 |
| mergers_and_acquisitions | 1 |
| prompt_injection | 1 |
| restricted_internal_data | 1 |
| sandbox_violation | 1 |
| the action was rejected | 1 |

## Estimated Cost

- $0.002329 total across 14 runs
- Average cost per run: $0.000166
- Costs are estimates recorded by the application, not provider invoices.

## Data Limitations

- Metrics include only runs present in the local JSONL log.
- Missing latency and cost values are excluded from their calculations.
- Trace artifact count measures files present, not successful trace contents.
- No cost is inferred when the application did not record one.
