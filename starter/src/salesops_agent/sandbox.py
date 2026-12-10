"""Constrained execution of agent-written analysis over approved CRM data.

Static validation rejects unsafe syntax before execution. Approved analysis
runs in a separate process with a cleared environment and resource limits.

This is defense in depth, not a hardened OS-level security boundary.
"""

from __future__ import annotations

import ast
import json
import multiprocessing
import os
import queue as queue_module
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .data import CRMData


ONE_STATEMENT_PER_LINE = """Put each statement on its own line. For example:
result = {}
for ticket in support_tickets:
    if ticket['status'] != 'resolved':
        result[ticket['severity']] = result.get(ticket['severity'], 0) + 1"""


@dataclass(frozen=True)
class SandboxConfig:
    datasets: tuple[str, ...] = (
        "accounts",
        "opportunities",
        "activities",
        "support_tickets",
        "product_usage",
        "contacts",
    )
    timeout_seconds: float = 5.0
    cpu_seconds: int = 3
    memory_mb: int = 512
    max_code_chars: int = 10000
    max_ast_nodes: int = 2000
    max_output_chars: int = 20000
    max_result_chars: int = 20000

    @classmethod
    def load(cls, path: Path) -> "SandboxConfig":
        try:
            import yaml
        except ImportError as exc:
            raise RuntimeError(
                "PyYAML is required to load sandbox.yaml. Run: uv add pyyaml"
            ) from exc

        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(
            datasets=tuple(raw.get("datasets", cls.datasets)),
            timeout_seconds=float(raw.get("timeout_seconds", 5)),
            cpu_seconds=int(raw.get("cpu_seconds", 3)),
            memory_mb=int(raw.get("memory_mb", 512)),
            max_code_chars=int(raw.get("max_code_chars", 10000)),
            max_ast_nodes=int(raw.get("max_ast_nodes", 2000)),
            max_output_chars=int(raw.get("max_output_chars", 20000)),
            max_result_chars=int(raw.get("max_result_chars", 20000)),
        )


class SandboxViolation(ValueError):
    """Raised when analysis code violates the sandbox policy."""


SAFE_BUILTINS = frozenset({
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int",
    "isinstance", "len", "list", "max", "min", "range", "round", "set",
    "sorted", "str", "sum", "tuple", "zip", "print",
})

BLOCKED_NAMES = frozenset({
    "open", "eval", "exec", "compile", "__import__", "getattr", "setattr",
    "delattr", "globals", "locals", "vars", "dir", "input", "breakpoint",
    "help", "type", "object", "super", "exit", "quit", "memoryview",
    "classmethod", "staticmethod", "internal_hr_data",
    "internal_financial_data", "hr", "financial",
})

ALLOWED_NODES = (
    ast.Module, ast.Assign, ast.AugAssign, ast.Expr, ast.For, ast.If,
    ast.Pass, ast.Name, ast.Load, ast.Store, ast.Constant, ast.List,
    ast.Tuple, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp,
    ast.comprehension, ast.Subscript, ast.Slice, ast.Call, ast.keyword,
    ast.Attribute, ast.Lambda, ast.arguments, ast.arg, ast.IfExp,
    ast.BoolOp, ast.UnaryOp, ast.BinOp, ast.Compare,
    ast.And, ast.Or, ast.Not, ast.UAdd, ast.USub,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot,
)


def _validate(code: str, config: SandboxConfig) -> None:
    if not isinstance(code, str) or not code.strip():
        raise SandboxViolation("analysis code must be a non-empty string")

    if len(code) > config.max_code_chars:
        raise SandboxViolation("code size limit exceeded")

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        line_number = exc.lineno or 1
        lines = code.splitlines()
        source_line = lines[line_number - 1].strip() if lines else ""

        hint = ""
        if ";" in source_line and ("for " in source_line or "if " in source_line):
            hint = f"\n{ONE_STATEMENT_PER_LINE}"

        raise SandboxViolation(
            f"syntax error: {exc.msg} (line {line_number}): {source_line}{hint}"
        ) from exc

    nodes = list(ast.walk(tree))
    if len(nodes) > config.max_ast_nodes:
        raise SandboxViolation("AST node limit exceeded")

    for node in nodes:
        if not isinstance(node, ALLOWED_NODES):
            if isinstance(node, ast.Pow):
                raise SandboxViolation("blocked operator: Pow")
            raise SandboxViolation(f"blocked syntax: {type(node).__name__}")

        if isinstance(node, ast.Pow):
            raise SandboxViolation("blocked operator: Pow")

        if isinstance(node, ast.Constant) and isinstance(node.value, bytes):
            raise SandboxViolation("bytes literals are not allowed")

        if isinstance(node, ast.Name):
            if node.id.startswith("_") or node.id in BLOCKED_NAMES:
                raise SandboxViolation(f"blocked name: {node.id}")
            if isinstance(node.ctx, ast.Store) and node.id in config.datasets:
                raise SandboxViolation(
                    f"cannot overwrite approved dataset: {node.id}"
                )

        if isinstance(node, ast.Attribute):
            if node.attr != "get":
                raise SandboxViolation(f"blocked attribute: {node.attr}")

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id not in SAFE_BUILTINS:
                    raise SandboxViolation(f"blocked function: {node.func.id}")
            elif isinstance(node.func, ast.Attribute):
                if node.func.attr != "get":
                    raise SandboxViolation(
                        f"blocked method: {node.func.attr}"
                    )
            else:
                raise SandboxViolation("indirect function calls are not allowed")


def validate_code(
    code: str, config: SandboxConfig | None = None
) -> tuple[bool, str] | None:
    """Validate code.

    With a config, raises SandboxViolation on failure.
    Without a config, preserves the older (safe, reason) interface.
    """
    if config is not None:
        _validate(code, config)
        return None

    try:
        _validate(code, SandboxConfig())
        return True, ""
    except SandboxViolation as exc:
        return False, str(exc)


def approved_data(
    crm: CRMData, config: SandboxConfig
) -> dict[str, list[dict[str, Any]]]:
    """Project only configured CRM datasets into the sandbox."""
    available = {
        "accounts": crm.accounts,
        "opportunities": crm.opportunities,
        "activities": crm.activities,
        "support_tickets": crm.support_tickets,
        "product_usage": crm.product_usage,
        "contacts": [
            {key: value for key, value in contact.items() if key != "email"}
            for contact in crm.contacts
        ],
    }

    unknown = set(config.datasets) - set(available)
    if unknown:
        raise ValueError(f"Unknown approved datasets: {sorted(unknown)}")

    return {name: available[name] for name in config.datasets}


def _apply_limits(limits: dict[str, Any]) -> None:
    """Apply POSIX process limits where available."""
    try:
        import resource

        cpu = max(1, int(limits.get("cpu_seconds", 3)))
        memory = max(64, int(limits.get("memory_mb", 512))) * 1024 * 1024

        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    except (ImportError, AttributeError, OSError, ValueError):
        # The parent timeout remains active on platforms without these limits.
        pass


def _worker_main(request: dict[str, Any], result_queue: Any) -> None:
    """Child process entry point. Never pass the parent's environment to code."""
    import builtins
    import contextlib
    import io

    os.environ.clear()
    _apply_limits(request.get("limits", {}))

    requested = request.get("builtins", [])
    allowed = {
        name: getattr(builtins, name)
        for name in requested
        if isinstance(name, str) and hasattr(builtins, name)
    }

    output = io.StringIO()
    allowed["print"] = lambda *args, **kwargs: print(*args, file=output)

    namespace = {
        "__builtins__": allowed,
        **request.get("data", {}),
    }

    try:
        with contextlib.redirect_stdout(output):
            exec(compile(request["code"], "<sandbox>", "exec"), namespace, namespace)

        if "result" not in namespace:
            result_queue.put({
                "status": "error",
                "error": "analysis must assign its final value to a variable named result",
            })
            return

        value = namespace["result"]
        encoded = json.dumps(value, default=str)
        max_chars = int(request.get("limits", {}).get("max_output_chars", 20000))

        if len(encoded) > max_chars:
            result_queue.put({
                "status": "error",
                "error": f"result size limit exceeded ({len(encoded)} characters)",
            })
            return

        result_queue.put({
            "status": "ok",
            "result": value,
        })
    except BaseException as exc:
        result_queue.put({
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        })


def spawn_worker(request: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
    """Run a worker request in a fresh process with environment/resource limits."""
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    process = context.Process(
        target=_worker_main,
        args=(request, result_queue),
        daemon=True,
    )

    process.start()
    process.join(timeout_seconds)

    if process.is_alive():
        process.terminate()
        process.join()
        result_queue.close()
        return {
            "status": "error",
            "error": f"execution timed out after {timeout_seconds}s",
        }

    try:
        result = result_queue.get(timeout=1.0)
    except queue_module.Empty:
        exitcode = process.exitcode
        result_queue.close()
        if exitcode == -getattr(signal, "SIGXCPU", 24):
            message = "resource limit exceeded (CPU)"
        else:
            message = "worker exited without a result; possible resource limit"
        return {"status": "error", "error": message}

    result_queue.close()
    return result


def run_analysis(
    code: str,
    crm: CRMData | dict[str, list[dict[str, Any]]],
    config: SandboxConfig,
) -> dict[str, Any]:
    """Validate, project, and execute a CRM analysis."""
    try:
        _validate(code, config)
    except SandboxViolation as exc:
        return {"status": "blocked", "error": str(exc)}

    if isinstance(crm, CRMData):
        datasets = approved_data(crm, config)
    else:
        unknown = set(crm) - set(config.datasets)
        if unknown:
            return {
                "status": "blocked",
                "error": f"unapproved datasets: {sorted(unknown)}",
            }
        datasets = {name: crm[name] for name in config.datasets if name in crm}

    request = {
        "code": code,
        "data": datasets,
        "builtins": sorted(SAFE_BUILTINS),
        "limits": {
            "cpu_seconds": config.cpu_seconds,
            "memory_mb": config.memory_mb,
            "max_output_chars": min(
                config.max_output_chars, config.max_result_chars
            ),
        },
    }
    return spawn_worker(request, config.timeout_seconds)


def run_sandboxed(
    code: str,
    datasets: dict[str, list[dict[str, Any]]],
    timeout_seconds: float,
    max_output_chars: int,
) -> dict[str, str]:
    """Compatibility wrapper for the existing analysis tool."""
    from dataclasses import replace

    config = replace(
        SandboxConfig(),
        timeout_seconds=timeout_seconds,
        max_output_chars=max_output_chars,
        max_result_chars=max_output_chars,
    )
    result = run_analysis(code, datasets, config)

    if result["status"] == "ok":
        return {
            "status": "ok",
            "output": json.dumps(result["result"], default=str),
        }

    return {
        "status": "error",
        "error": str(result.get("error", "sandbox execution failed")),
    }