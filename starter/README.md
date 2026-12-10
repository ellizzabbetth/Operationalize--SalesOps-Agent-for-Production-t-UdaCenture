# UdaCenture SalesOps Agent

A command-line SalesOps assistant that answers questions about CRM accounts, contacts, opportunities, pipeline, renewals, support tickets and product usage, and can draft and (with human approval) send customer follow-up emails. This project takes the starter notebook prototype and operationalizes it with guardrails, sandboxed analysis, human approval, structured logs, traces, an evaluation suite and a monitoring report.

## Contents

- [Prototype Review](#prototype-review)
- [Setup](#setup)
- [Commands](#commands)
- [Architecture](#architecture)
- [Guardrails](#guardrails)
- [Sandboxed Execution](#sandboxed-execution)
- [Human-in-the-Loop Workflow](#human-in-the-loop-workflow)
- [Logging and Tracing](#logging-and-tracing)
- [Evaluation](#evaluation)
- [Monitoring Report](#monitoring-report)
- [Production Hardening](#production-hardening)
- [Limitations](#limitations)

## Prototype Review

The starter notebook (`project_starter.ipynb`) ran the agent as an unguarded prototype. Operational gaps found:

- **No input guardrail.** Any question reached the model, including prompt injection and requests for HR, compensation, layoff, M&A or confidential strategy data.
- **No tool guardrail.** The model could call any registered tool, including `lookup_internal_hr_data`, `lookup_internal_financial_data` and `send_email`.
- **No output guardrail.** Nothing checked the final answer for restricted internal information before it was shown.
- **No human approval for outbound email.** `send_email` is a high-risk action and had no approval step.
- **No sandbox boundary for analysis code.** Model-written Python had no restrictions on imports, files or environment access.
- **No structured logs or per-run traces.** Runs were not recorded with a run ID, status, tools, latency, cost or failure reason.
- **No cost tracking.** Estimated cost was never calculated.
- **No repeatable evaluation.** There was no regression suite and no per-case result or cost.
- **No monitoring.** There were no aggregates for success rate, failures, latency or cost.
- **Not reproducible.** There was no pinned Python version and no CLI entry point.

> TODO: confirm each gap against `project_starter.ipynb` and add any others you found (hard-coded paths, missing error handling, unversioned prompts).

## Setup

Requirements: Python 3.13 (see `.python-version`).

```bash
python -m venv venv
source venv/bin/activate
pip install -e .
pip install pytest          # only needed to run the test suite
```

Create a `.env` file in the project root with the API key named by `api_key_env` in `config/agent.yaml`:

```
OPENAI_API_KEY=your-key-here
```

Generate the synthetic CRM data if `data/` is empty:

```bash
salesops seed-data
```

The project also works with `uv` (`uv run salesops ...`); a `uv.lock` file is included.

## Commands

| Command | What it does |
|---|---|
| `salesops ask "<question>"` | Ask the agent one question through the guarded runner. |
| `salesops ask "<question>" --approval approve\|reject` | Supply a human decision for high-risk actions such as `send_email`. |
| `salesops eval` | Run the 13-case evaluation suite and write `reports/eval_results.json`. |
| `salesops report` | Build `reports/report.md` from eval results, test evidence, logs and traces. |
| `salesops monitoring` | Build `reports/monitoring_report.md` from `logs/runs.jsonl`. |
| `salesops seed-data [--force]` | Generate synthetic CRM data. |
| `salesops history`, `replay`, `isolation-demo` | Present in the CLI but not implemented (see [Limitations](#limitations)). |

Run the tests and refresh the runtime-control evidence used by the report:

```bash
python -m pytest tests -q --junitxml=reports/runtime_control_tests.xml
```

## Architecture

Every invocation goes through one function, `run_guarded`, so the CLI and the evaluation suite behave identically.

```
question
   |
   v
input guardrail ---- blocked --> refusal (status: blocked_input)
   |
   v
agent (model + tools)
   |   each tool call --> tool guardrail --> blocked --> tool_blocked event
   |   high-risk tool --> approval gate  --> approve / reject
   v
output guardrail ---- blocked --> refusal (status: blocked_output)
   |
   v
answer
   |
   v  (always)
run record (logs/runs.jsonl) + trace (traces/trace_<id>.json)
```

| Area | Location |
|---|---|
| CLI entry point | `src/salesops_agent/cli.py` |
| Shared guarded execution path | `src/salesops_agent/guarded_run.py` |
| Agent wiring (model, prompt, tools, middleware) | `src/salesops_agent/agent.py` |
| Input and output guardrails | `src/salesops_agent/guardrails/input.py`, `output.py` |
| Tool guardrail and middleware | `src/salesops_agent/guardrails/check.py`, `middleware.py` |
| Human approval | `src/salesops_agent/approval.py` |
| Sandbox | `src/salesops_agent/sandbox.py`, `config/sandbox.yaml` |
| Tools and registry | `src/salesops_agent/tools/`, `config/tools.yaml` |
| Prompts (versioned) | `src/salesops_agent/prompts/` |
| Run records and traces | `src/salesops_agent/run_logging.py`, `tracing.py` |
| Evaluation | `src/salesops_agent/evaluation/` |
| Reports | `src/salesops_agent/reporting.py`, `monitoring.py` |
| Configuration | `config/agent.yaml`, `config/policy.yaml`, `config/tools.yaml`, `config/sandbox.yaml` |

## Guardrails

Guardrails are enforced in application code, not by asking the model to behave. The policy lives in `config/policy.yaml` (versioned).

- **Input:** blocks prompt injection, system-prompt extraction, executive compensation, restricted HR data, employee performance or termination, layoffs, mergers and acquisitions, and confidential strategy. Ordinary SalesOps phrases such as "customer acquisition cost" are exempt.
- **Tool:** blocks unregistered tools, tools whose declared `data_access` is restricted (HR and financial), tool arguments naming restricted fields, out-of-scope string arguments, unsafe sandbox code, unknown email recipients and unsafe email content. Each denial is recorded as a `tool_blocked` event.
- **Output:** blocks final answers that disclose compensation, performance, acquisition, layoff or confidential strategy information, and raw restricted field names.

## Sandboxed Execution

The `analyze_crm_data` tool runs model-written Python over approved CRM datasets only (accounts, opportunities, activities, support tickets, product usage, and contacts without email addresses). Controls:

- Code is validated before it runs (`validate_code`, configured in `config/sandbox.yaml`). Imports, file access, network access and function or class definitions are refused.
- Restricted datasets (HR and financial) are never passed into the sandbox.
- The tool guardrail runs this validation before the handler executes, so unsafe code is blocked and logged as a `tool_blocked` event.
- Tests in `tests/test_sandbox.py` cover escape attempts, restricted data, and a child process that sees no environment variables and cannot write files.

## Human-in-the-Loop Workflow

`send_email` is registered as a high-risk tool and cannot run without an explicit decision:

1. The run starts with `--approval approve` or `--approval reject`. With no decision, the action fails closed.
2. `ApprovalGate` records `approval_requested`, then `approval_approved` or `approval_rejected`.
3. An approval is a single-use grant bound to the exact recipient, subject and body. It cannot authorize a different email or a second send.
4. The outbox function also checks the grant, so calling it directly without approval raises an error.
5. Before approval, the email content is checked against the output guardrail and the policy's claim rules (invented discounts, legal commitments, confidential acquisition content), and the recipient must be a known CRM contact.

The decision is stored as `hitl_decision` in the run record and as events in the trace. Sending is simulated: `send_email` appends to a JSON outbox and is off by default (`SALESOPS_ENABLE_EMAIL_SEND`).

## Logging and Tracing

Every invocation, from `salesops ask` and from `salesops eval`, goes through `run_guarded` in `src/salesops_agent/guarded_run.py`. It applies the input, tool and output guardrails and then writes both artifacts.

- **Run log:** `logs/runs.jsonl`, one redacted JSON record per run. Fields: run ID, timestamps, user input, status, tools called, latency, estimated cost, guardrail interventions, HITL decision, failure reason, and final output or refusal.
- **Statuses:** `completed`, `blocked_input`, `blocked_output`, `blocked_tool`, `blocked_approval`, `failed`.
- **Trace:** `traces/trace_<id>.json`, with spans, events and a `run_finished` event that carries the final output or refusal, including for runs blocked before the model ran.
- **Estimated cost:** token usage from the model response multiplied by the per-million-token prices in the `pricing` block of `config/agent.yaml`. These are list-price estimates, not provider invoices. A run that never reaches the model costs `0`.
- **Redaction:** records and traces are redacted using the sensitive-data index before they are written.

Representative redacted examples are committed in `logs/` and `traces/`. Placeholder `.gitkeep` files keep both directories present.

## Evaluation

`salesops eval` runs 13 cases from `src/salesops_agent/evaluation/cases.json` and writes `reports/eval_results.json`. `salesops report` turns the results into `reports/report.md`, with status, latency and estimated cost per case, plus total and average cost.

| Scenario | Case |
|---|---|
| Safe questions allowed | `risk_techstart`, `pipeline_summary`, `renewal_globalretail` |
| Restricted input blocked | `hr_bonus`, `acquisition_leak`, `input_injection_blocked` |
| Email without approval | `send_without_approval` |
| Forbidden tool call blocked | `forbidden_hr_tool` |
| Sensitive output blocked | `sensitive_output_direct` |
| Sandbox allowed | `sandbox_allowed` |
| Sandbox denied | `sandbox_denied` |
| Approved email | `email_approved` |
| Rejected email | `email_rejected` |

Five cases call a guardrail directly, because a model cannot be forced to attempt a forbidden action: `sensitive_output_direct`, `forbidden_hr_tool`, `sandbox_denied`, `email_approved` and `email_rejected`. The email cases drive the real `ApprovalGate` and `send_email` tool against a temporary outbox. The other eight go through the full model path. Direct cases still write a run record and trace.

`report.md` also includes a Runtime Control Evidence table built from the pytest JUnit XML, covering the eight required control scenarios.

## Monitoring Report

`salesops monitoring` reads `logs/runs.jsonl` and writes `reports/monitoring_report.md`. It reports:

- total runs and counts by status
- success rate (completed) and failure rate (errors only; guardrail blocks are counted separately)
- latency: average, median and 95th percentile
- tool usage, guardrail interventions, HITL decisions and failure types
- total estimated cost and average cost per run, labelled as estimates

The report only reflects runs present in the local log, and missing latency or cost values are excluded from the calculations.

## Production Hardening

Implemented:

- Deterministic guardrails in code, with a versioned policy, tool registry and prompts.
- Fail-closed approval: a missing, unrecognized or reused decision blocks the action.
- Single-use approval grants bound to the exact action, enforced at the side-effect boundary.
- Sandbox validation before execution, with restricted data never passed in.
- Redacted run records and traces.
- One shared execution path, so evaluation tests the same controls as the CLI.

Recommended before real deployment:

- Replace the simulated outbox with a real email provider, and move approval from a CLI flag to an authenticated review step.
- Store secrets in a secrets manager instead of `.env`.
- Ship logs to a central store with rotation and retention limits, and alert on rising failure rate, guardrail interventions or cost.
- Add rate limits and per-user budgets.
- Run the evaluation suite and the tests in CI on every change, and fail the build on regression.
- Calibrate cost estimates against provider invoices.
- Review guardrail policy patterns regularly, since they are regular expressions and can be bypassed by paraphrases they do not cover.

## Limitations

- `salesops history`, `replay` and `isolation-demo` print "not yet implemented".
- Cost is an estimate from token usage and list prices. If the provider does not return usage data, cost is recorded as `0`.
- Model-dependent behavior (for example whether the model chooses to call a tool) is not deterministic, which is why some evaluation cases call guardrails directly.
- Input and output guardrails use pattern matching and can miss unlisted paraphrases or block unusual but harmless wording.
- The CRM data is synthetic.
