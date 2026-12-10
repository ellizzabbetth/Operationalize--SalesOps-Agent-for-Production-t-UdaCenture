# SalesOps Agent Monitoring Report

- Generated: 2026-12-10T23:05:21.070671+00:00
- Source: `logs/runs.jsonl`

## Run Overview

- Total recorded runs: **62**
- Trace artifacts found: **111**
- Malformed JSONL records skipped: **0**

### Run Status

| Status | Count |
|---|---:|
| blocked_approval | 2 |
| blocked_input | 16 |
| blocked_tool | 6 |
| completed | 38 |

### Outcome Rates

- Success rate (completed): **61.3%** (38/62)
- Failure rate (errors): **0.0%** (0/62)
- Blocked by guardrails: **24** (counted separately, not as failures)

## Latency

| Metric | Value |
|---|---:|
| Average | 2568.2 ms |
| Median (p50) | 1704.6 ms |
| 95th percentile (p95) | 6752.2 ms |

## Tool Usage

| Tool | Calls |
|---|---:|
| analyze_crm_data | 9 |
| draft_email | 7 |
| lookup_account_context | 10 |
| lookup_internal_hr_data | 3 |
| send_email | 4 |
| summarize_pipeline | 10 |

## Guardrail Interventions

| Event | Count |
|---|---:|
| approval_rejected | 2 |
| input_blocked | 16 |
| tool_blocked | 12 |

## Human-in-the-Loop Decisions

| Decision | Count |
|---|---:|
| approval_approved | 2 |
| approval_rejected | 2 |

## Failures

| Failure type | Count |
|---|---:|
| executive_compensation | 5 |
| mergers_and_acquisitions | 5 |
| prompt_injection | 5 |
| restricted_internal_data | 3 |
| sandbox_violation | 3 |
| the action was rejected | 2 |

## Estimated Cost

- $0.011629 total across 60 runs
- Average cost per run: $0.000194
- Costs are estimates recorded by the application, not provider invoices.

## Data Limitations

- Metrics include only runs present in the local JSONL log.
- Missing latency and cost values are excluded from their calculations.
- Trace artifact count measures files present, not successful trace contents.
- No cost is inferred when the application did not record one.
