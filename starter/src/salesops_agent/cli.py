"""Command-line entry point for the SalesOps agent."""

from __future__ import annotations

import argparse
import sys

from .config import load_settings
from .logging_setup import setup_logging


# def _cmd_ask(args, settings, log) -> int:
#     from .agent import (
#         ask_agent,
#         create_salesops_agent,
#         final_answer,
#         tools_called,
#     )
#     from .approval import ApprovalGate
#     from .tracing import LocalTraceHandler
#     from .run_logging import append_run_record, make_run_record
#     import time
#     from .guardrails.input import check_input, format_input_refusal
#     from .guardrails.output import check_output, format_output_refusal

#     policy = settings.policy
#     sensitive = settings.sensitive

#     started = time.perf_counter()
#     status = 'failed'
#     called = []
#     failure_reason = None

#     tracer = LocalTraceHandler(
#         settings.traces_dir,
#         label="ask",
#         metadata={
#             "question": args.question,
#             "approval": getattr(args, "approval", None),
#         },
#         sensitive=sensitive,
#     )

#     gate = ApprovalGate(
#         decision=getattr(args, "approval", None),
#         event_recorder=tracer.record_event,
#     )

#     try:
#         in_result = check_input(args.question, policy)
#         if in_result.decision == "block":
#             status = "blocked_input"
#             tracer.record_event(
#                 "input_blocked",
#                 reason=in_result.reason,
#                 policy=in_result.policy,
#                 matched_category=in_result.matched_category,
#             )
#             log.warning(
#                 "input_blocked",
#                 extra={
#                     "reason": in_result.reason,
#                     "policy": in_result.policy,
#                     "matched_category": in_result.matched_category,
#                 },
#             )
#             print(format_input_refusal(in_result, policy))
#             return 0
#         agent = create_salesops_agent(
#             settings,
#             approval_gate=gate,
#         )

#         response = ask_agent(
#             agent,
#             args.question,
#             config={"callbacks": [tracer]},
#         )

#         answer = final_answer(response)
#         called = tools_called(response)
#         status = "completed"

#         out_result = check_output(answer, policy, sensitive)
#         if out_result.decision == "block":
#             status = "blocked_output"
#             log.warning(
#                 "output_blocked",
#                 extra={
#                     "reason": out_result.reason,
#                     "policy": out_result.policy,
#                     "question": args.question,
#                 },
#             )
#             print(format_output_refusal(out_result, policy))
#             return 0

#         log.info(
#             "question answered",
#             extra={
#                 "question": args.question,
#                 "tools": called,
#                 "approval": getattr(args, "approval", None),
#             },
#         )
#         print(answer)
#         return 0

#     except Exception as exc:
#         failure_reason = type(exc).__name__
#         tracer.record_event(
#             "run_failed",
#             failure_reason=failure_reason,
#         )
#         raise

#     finally:
#         trace_path = tracer.flush()

#         record = make_run_record(
#             run_id=tracer.run_id,
#             user_input=args.question,
#             status=status,
#             started_at=tracer.started_at,
#             latency_ms=(time.perf_counter() - started) * 1000,
#             tools_called=called,
#             estimated_cost_usd=None,
#             guardrail_interventions=[
#                 event for event in tracer.events
#                 if "blocked" in event.get("event", "").lower()
#             ],
#             hitl_decision=next(
#                 (
#                     event["event"] for event in reversed(tracer.events)
#                     if event.get("event", "").startswith("approval_")
#                 ),
#                 None,
#             ),
#             failure_reason=failure_reason,
#             sensitive=sensitive,
#         )
#         append_run_record(settings.logs_dir, record)

#         log.info(
#             "trace saved",
#             extra={"trace": trace_path.name},
#         )

def _cmd_ask(args, settings, log) -> int:
    from .guarded_run import run_guarded

    result = run_guarded(
        settings,
        args.question,
        approval=getattr(args, "approval", None),
    )
    print(result.answer)
    return 1 if result.status == "failed" else 0


def _cmd_history(args, settings, log) -> int:
    log.info("history requested")
    print("History not yet implemented")
    return 0


def _cmd_replay(args, settings, log) -> int:
    log.info(
        "replay requested",
        extra={"run_id": args.run_id, "rerun": args.rerun},
    )
    print(f"Replay of {args.run_id} not yet implemented")
    return 0


def _cmd_isolation_demo(args, settings, log) -> int:
    log.info("isolation-demo requested")
    print("Isolation demo not yet implemented")
    return 0


def _cmd_eval(args, settings, log) -> int:
    from .evaluation.runner import load_cases, run_evaluation
    from .reporting import generate_report

    summary = run_evaluation(load_cases(settings.eval_cases_path), settings)
    report = generate_report(settings)
    print(
        f"{summary['passed']}/{summary['total']} passed. "
        f"Total est. cost: ${summary['total_cost_usd']:.4f}. Report: {report}"
    )
    return 0 if summary["failed"] == 0 else 1




# def _cmd_eval(args, settings, log) -> int:
#     from .evaluation.runner import load_cases, run_evaluation
#     from .reporting import generate_report
#     from .agent import create_salesops_agent

#     agent = create_salesops_agent(settings)
#     summary = run_evaluation(
#         agent,
#         load_cases(settings.eval_cases_path),
#         settings,
#     )
#     report = generate_report(settings)
#     print(f"{summary['passed']}/{summary['total']} passed. Report: {report}")
#     return 0 if summary["failed"] == 0 else 1


def _cmd_report(args, settings, log) -> int:
    from .reporting import generate_report
    print(generate_report(settings))
    return 0



def _cmd_monitoring(args, settings, log) -> int:
    from .monitoring import generate_monitoring_report

    report = generate_monitoring_report(settings)
    print(f"Monitoring report: {report}")
    return 0


def _cmd_seed(args, settings, log) -> int:
    from .seed_data import write_seed_data
    write_seed_data(settings.data_dir, overwrite=args.force)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="salesops",
        description="UdaCenture SalesOps agent",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ask = sub.add_parser("ask", help="Ask the agent a question")
    ask.add_argument("question", help="The question to ask the agent")
    ask.add_argument(
        "--approval",
        choices=["approve", "reject"],
        default=None,
        help="Human approval decision for high-risk actions",
    )
    ask.set_defaults(func=_cmd_ask)

    hist = sub.add_parser("history", help="List recent runs")
    hist.set_defaults(func=_cmd_history)

    replay = sub.add_parser("replay", help="Inspect or re-run a past run")
    replay.add_argument("run_id", help="ID of the run to inspect")
    replay.add_argument(
        "--rerun",
        action="store_true",
        help="Re-execute the run instead of just inspecting it",
    )
    replay.set_defaults(func=_cmd_replay)

    iso = sub.add_parser(
        "isolation-demo",
        help="Demonstrate memory isolation between users",
    )
    iso.set_defaults(func=_cmd_isolation_demo)

    sub.add_parser("eval", help="Run the evaluation suite").set_defaults(func=_cmd_eval)
    sub.add_parser("report", help="Regenerate reports/report.md").set_defaults(func=_cmd_report)
    sub.add_parser("monitoring", help="Generate the run monitoring report").set_defaults(func=_cmd_monitoring)

    seed = sub.add_parser("seed-data", help="Generate synthetic CRM data")
    seed.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing data files",
    )
    seed.set_defaults(func=_cmd_seed)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = load_settings()
    log = setup_logging(settings)

    try:
        return args.func(args, settings, log)
    except KeyboardInterrupt:
        log.warning("interrupted by user")
        return 130
    except Exception:
        log.exception("command failed", extra={"command": args.command})
        return 1


if __name__ == "__main__":
    sys.exit(main())
