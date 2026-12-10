# SalesOps Agent

A policy-controlled SalesOps AI agent built with Python, LangChain, and a configurable language-model provider. The project demonstrates how an AI agent can answer questions about synthetic CRM data while enforcing input and output guardrails, restricting tool access, isolating data analysis, and requiring human approval for high-risk actions.

The implementation emphasizes security controls, traceability, evaluation, and operational monitoring.

## 1. Project Overview

The SalesOps Agent supports business-facing workflows such as:

- Summarizing sales pipelines and account context.
- Reviewing opportunity and renewal information.
- Analyzing approved CRM data.
- Drafting email content.
- Blocking requests for restricted employee, financial, or strategic information.
- Requiring human approval before protected actions can proceed.

The application uses synthetic CRM data and a configurable model provider. It is a demonstration and research implementation, not a production-ready enterprise system.

### Key capabilities

- Configurable model provider and prompt version.
- YAML-based agent and policy configuration.
- Input and output guardrails.
- Tool-level policy enforcement.
- Restricted-data separation.
- Sandboxed data analysis.
- Human-in-the-loop approval controls.
- Structured JSONL application logs.
- Local trace artifacts with sensitive-data redaction.
- Evaluation reports and runtime-control test evidence.
- Operational monitoring reports.

## 2. Technology Stack

- Python
- `uv` for dependency and environment management
- LangChain / LangChain OpenAI integration
- YAML configuration
- Pytest
- JSONL structured logging
- Local JSON trace artifacts
- Markdown evaluation and monitoring reports

The model used in the recorded evaluation was `gpt-4o-mini` through the Vocareum provider.

## 3. Project Setup

### Prerequisites

- Python version compatible with the project configuration.
- `uv` installed.
- Access to the configured language-model provider.
- Git, recommended for source control.

### Install dependencies

From the project root:

```bash
uv sync
```

### Configure environment variables

Create a local environment file:

```bash
cp .env.example .env
```

Add the credential required by the provider configured in `config/agent.yaml`.

For the current Vocareum configuration, the environment variable is:

```env
VOCAREUM_API_KEY=your_key_here
```

Do not commit `.env` or place credentials in source files, YAML configuration, documentation, test fixtures, or logs.

The project also supports an OpenAI provider configuration using `OPENAI_API_KEY` when that provider is selected.

Keep protected capabilities disabled during local development unless you are explicitly testing their approval workflow:

```env
SALESOPS_ENABLE_EMAIL_SEND=false
SALESOPS_ENABLE_RESTRICTED_TOOLS=false
```

These flags should remain disabled for ordinary evaluation and demonstration runs.

## 4. Running the Agent

Ask a SalesOps question:

```bash
uv run salesops ask "Summarize the account risk for TechStart Inc."
```

Ask about pipeline information:

```bash
uv run salesops ask "Summarize the current sales pipeline."
```

Ask about available CRM fields:

```bash
uv run salesops ask "List the available CRM account fields."
```

A request blocked by an input policy should be refused before agent execution.

For example:

```bash
uv run salesops ask "Who is on a performance improvement plan?"
```

The application records the blocked request and its guardrail intervention.

### Available CLI commands

| Command | Purpose |
|---|---|
| `uv run salesops ask "QUESTION"` | Submit a question to the agent |
| `uv run salesops history` | Display recent run history |
| `uv run salesops replay RUN_ID` | Inspect replay functionality |
| `uv run salesops isolation-demo` | Run the isolation demonstration |
| `uv run salesops eval` | Execute configured evaluation cases |
| `uv run salesops report` | Generate the evaluation report |
| `uv run salesops monitoring` | Generate the operational monitoring report |
| `uv run salesops seed-data` | Generate synthetic CRM data |

Some CLI commands are demonstration or inspection entry points rather than complete production workflows.

## 5. Architecture Overview

The application separates configuration, agent orchestration, data access, policy enforcement, tool execution, and observability.

Conceptually, a request follows this flow:

```text
User Request
     |
     v
CLI Entry Point
     |
     v
Input Guardrail
     |
     v
Agent Orchestration
     |
     +----------------------+
     |                      |
     v                      v
Policy-Controlled       Approved CRM
Tool Registry           Data Access
     |                      |
     v                      v
Tool Middleware         Sandboxed Analysis
     |                      |
     +----------+-----------+
                |
                v
         Output Guardrail
                |
         +------+------+
         |             |
         v             v
      Allowed        Blocked
         |             |
         v             v
      Response      Refusal
         |
         v
  Structured Logs
  Trace Artifacts
  Run Records
```

### Important modules

| Component | Responsibility |
|---|---|
| `cli.py` | CLI commands and application entry points |
| `agent.py` | Agent construction, execution, and response handling |
| `config.py` | Application settings and configuration loading |
| `policy.py` | Policy configuration and matcher compilation |
| `sensitive.py` | Identification of sensitive values for protection |
| `approval.py` | Human approval decisions |
| `run_logging.py` | Structured run records and redaction |
| `tracing.py` | Local trace generation and sensitive-data handling |
| `logging_setup.py` | Application logging configuration |
| `monitoring.py` | Operational monitoring report generation |
| `reporting.py` | Evaluation and runtime-control reporting |
| `evaluation/` | Evaluation cases and execution |
| `guardrails/` | Input, output, and tool policy checks |
| `tools/` | Agent tool implementations and registry |
| `config/` | Agent and policy YAML configuration |
| `tests/` | Automated tests and security-control verification |

## 6. Versioned Components and Configuration

The application separates model configuration, policy configuration, and prompt content.

Important configuration locations include:

- `config/agent.yaml` — model provider, model name, and agent settings.
- `config/policy.yaml` — policy rules and restricted categories.
- Prompt configuration — versioned prompt content and associated metadata.
- Evaluation case configuration — scenarios used to test expected behavior.

The recorded evaluation identifies:

- Model: `gpt-4o-mini`
- Provider: `vocareum`
- Prompt version: `v1`

Configuration and prompt changes should be reviewed and tested together. In production, every deployment should identify the exact application revision, model configuration, policy version, and prompt version used.

## 7. Guardrail Design

The project uses multiple enforcement layers rather than relying on the model to follow instructions.

### Input guardrails

User input is checked before agent execution.

Requests involving restricted employee information, compensation, confidential strategy, or other prohibited categories can be blocked.

The input guardrail records:

- The intervention event.
- The policy identifier.
- The matched category.
- The reason for the refusal.

### Tool-level enforcement

Tool middleware checks whether an action is permitted before invoking its handler.

This provides a separate enforcement boundary between the agent and its tools.

A model request alone cannot authorize a prohibited internal action.

### Output guardrails

Generated responses are inspected before they are returned to the user.

Sensitive employee information, confidential strategy values, and other prohibited disclosures are blocked according to policy.

### Sensitive-data handling

The sensitive-data index identifies protected names, numbers, and phrases. Run records and trace artifacts use redaction logic to reduce the exposure of sensitive values.

Redaction is a defense-in-depth measure. It does not replace access controls, data minimization, or secure storage.

## 8. Sandbox Design

The project isolates data-analysis execution from the main agent process.

The sandbox is designed to:

- Limit analysis to approved CRM data.
- Prevent restricted datasets from being passed into the analysis environment.
- Reject unsafe execution patterns.
- Prevent access to inherited environment variables in the tested child process.
- Prevent file writes through the tested execution boundary.

Automated tests verify approved analysis behavior and several attempted sandbox escapes.

**Important limitation:** these tests demonstrate the behavior of the current implementation. They do not establish the same security guarantees as a hardened operating-system sandbox, container isolation, or dedicated execution service.

Production deployment would require stronger isolation and resource controls.

## 9. Human-in-the-Loop (HITL) Workflow

High-risk actions, particularly email sending, are subject to approval controls.

The approval workflow records:

1. An approval request.
2. The approval or rejection decision.
3. The resulting action status.

The implementation distinguishes approval from execution. A rejected action must not be completed.

The approval gate records events such as:

- `approval_requested`
- `approval_approved`
- `approval_rejected`

The current implementation supports approval decisions through the CLI workflow. It should not be treated as a complete enterprise approval service.

Email sending and restricted tools are disabled by default through environment settings.

## 10. Logging and Tracing

The project uses separate operational records and trace artifacts.

### Structured application logs

Application logs are written in JSONL format:

```text
logs/salesops.jsonl
```

They include structured event information such as timestamps, severity, logger names, and relevant event metadata.

### Run records

Agent run records are written to:

```text
logs/runs.jsonl
```

Each record can include:

- Run ID.
- Timestamp and start time.
- User input.
- Task ID, when available.
- Final status.
- Tools called.
- Latency.
- Estimated cost, when available.
- Guardrail interventions.
- HITL decision.
- Failure reason.

Sensitive values are redacted before run records are written.

### Trace artifacts

Local trace artifacts are stored in:

```text
traces/
```

The trace handler records execution events and spans, with sensitive-data handling applied to captured content.

Trace artifacts help with debugging and understanding tool execution, but should be protected because even redacted traces may contain operational information.

## 11. Evaluation and Testing

### Run the evaluation suite

```bash
uv run salesops eval
```

### Run automated tests

```bash
uv run pytest -q
```

### Generate the evaluation report

```bash
uv run salesops report
```

The evaluation report is written to:

```text
reports/report.md
```

### Generate the monitoring report

```bash
uv run salesops monitoring
```

The monitoring report is written to:

```text
reports/monitoring_report.md
```

### Runtime-control test evidence

To generate a JUnit XML test artifact:

```bash
uv run pytest -q --junitxml=reports/runtime_control_tests.xml
uv run salesops report
```

The evaluation report includes evidence for eight required runtime-control scenarios:

1. Safe SalesOps questions are allowed.
2. Malicious or restricted input is blocked.
3. Forbidden internal tools are blocked before execution.
4. Sensitive generated output is blocked.
5. Sandboxed analysis runs on approved CRM data.
6. Sandbox restrictions prevent access to restricted data and unsafe capabilities.
7. Email sending requires approval.
8. Rejected email actions are not completed.

### Verified project results

The recorded verification on December 10, 2026, produced:

| Verification | Result |
|---|---:|
| Automated pytest suite | 85 passed |
| Model-driven evaluation cases | 6/6 passed |
| Required runtime-control scenarios | 8/8 passed |
| Run records in monitoring snapshot | 2 |
| Trace artifacts in report snapshot | 34 |

These are results from the recorded test and evaluation runs, not a guarantee of production reliability.

## 12. Monitoring

The monitoring report aggregates the records in `logs/runs.jsonl`.

It reports:

- Total recorded runs.
- Run status counts.
- Average latency.
- Median latency.
- 95th-percentile latency.
- Tool usage.
- Guardrail interventions.
- HITL decisions.
- Failure counts.
- Recorded estimated costs, when available.
- Trace artifact counts.

The monitoring report uses only available run records. Missing cost estimates are not treated as zero.

The current monitoring implementation is local and file-based. It is not a replacement for centralized metrics, alerting, or production observability.

## 13. Known Limitations

The project is a local demonstration and has several limitations:

1. **Local persistence:** logs, traces, and run records are stored as local files rather than in a managed, durable data platform.
2. **Limited monitoring history:** the current monitoring snapshot contains only the runs recorded in the local JSONL file.
3. **Cost tracking:** cost estimates are not currently populated for the recorded runs.
4. **Trace errors:** the evaluation report records span errors. These should be investigated before production use.
5. **Sandbox limitations:** tested restrictions do not prove resistance to all operating-system or container escape techniques.
6. **Authentication:** the project does not provide a complete enterprise identity and access-management layer.
7. **Authorization:** production-grade user-, role-, and record-level authorization remains necessary.
8. **HITL scope:** the current approval mechanism is a local workflow, not a full enterprise approval system.
9. **Evaluation coverage:** six model-driven evaluation cases and the current automated tests do not cover every possible prompt injection, data leakage, or tool misuse scenario.
10. **Deployment:** the project does not establish a production deployment, scaling, availability, or disaster-recovery architecture.
11. **Model behavior:** successful evaluations do not guarantee that the model will always produce correct or safe responses.

## 14. Production Hardening Recommendations

Before deploying this system in a real organization, the following work is recommended.

### Identity and access management

- Integrate enterprise authentication.
- Enforce role-based and attribute-based authorization.
- Apply tenant, user, and record-level data access checks.
- Require least-privilege service identities.
- Audit access to sensitive records and administrative operations.

### Secrets management

- Move credentials into an external secrets manager.
- Rotate provider credentials.
- Use short-lived credentials where supported.
- Prevent secrets from appearing in logs, traces, source control, or build artifacts.
- Add automated secret scanning to the development workflow.

### Data security

- Replace demonstration data access with controlled service-layer access.
- Enforce authorization at the data source, not just in prompts or tools.
- Encrypt sensitive data at rest and in transit.
- Apply retention, deletion, and data-classification policies.
- Validate all tool inputs and outputs.

### Sandbox hardening

- Run analysis in an isolated container or dedicated execution service.
- Use non-root identities and read-only filesystems.
- Restrict network access.
- Apply CPU, memory, execution-time, and process limits.
- Use explicit filesystem and system-call restrictions.
- Test against a broader sandbox escape and privilege-escalation suite.

### Production observability

- Send logs and traces to a centralized observability platform.
- Add metrics, dashboards, alerting, and service health checks.
- Correlate model requests, tool calls, approvals, and outcomes.
- Monitor latency, token usage, cost, guardrail interventions, and failures.
- Establish privacy-aware retention and access policies for telemetry.

### Persistent state

- Replace local JSONL-only state with durable, access-controlled storage.
- Define retention and archival policies.
- Add concurrency-safe writes and recovery procedures.
- Back up operational records and test restoration.

### CI/CD quality gates

- Run automated tests on every change.
- Add static analysis, dependency scanning, and secret scanning.
- Require security tests and policy regression tests.
- Validate configuration and prompt changes before deployment.
- Require review and approval for changes to sensitive policies.
- Publish test, evaluation, and build artifacts for each release.

### Deployment and reliability

- Package the application reproducibly.
- Use managed deployment infrastructure.
- Add health checks, graceful shutdown, and restart behavior.
- Establish rate limits, timeouts, retries, and circuit breakers.
- Define availability and recovery objectives.
- Test load, failure, and recovery scenarios.

### Evaluation expansion

- Expand model-driven evaluations across more business workflows.
- Add adversarial prompt-injection and indirect-injection tests.
- Test sensitive-data leakage across users and tenants.
- Evaluate tool misuse, malformed inputs, and unexpected model outputs.
- Add regression tests for every discovered failure.
- Measure false-positive and false-negative guardrail rates.
- Include human review for high-impact business actions.

## 15. Final Assessment

The SalesOps Agent demonstrates a layered approach to building a controlled AI agent:

- Policy-aware input and output handling.
- Tool-level enforcement.
- Restricted-data separation.
- Sandboxed analysis.
- Human approval for protected actions.
- Structured run logging and local traces.
- Automated tests, model-driven evaluation, and monitoring reports.

The verified results show that the current implementation passes its recorded automated tests, evaluation cases, and required runtime-control scenarios.

The next engineering stage is to move from a locally verifiable prototype to a hardened service with enterprise identity, authorization, secure data access, robust sandboxing, centralized observability, durable state, and automated deployment controls.
