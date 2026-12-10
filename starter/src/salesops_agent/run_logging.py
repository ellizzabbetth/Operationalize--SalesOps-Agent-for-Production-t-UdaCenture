"""Privacy-aware JSONL records for complete agent runs."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


EMAIL_RE = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)
SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret|password)"
    r"(\s*[:=]\s*)[^\s,;]+"
)
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")


def redact_text(value: str, sensitive: Any = None) -> str:
    """Redact common credentials and values from the restricted-data index."""
    text = str(value)

    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = SECRET_RE.sub(r"\1\2[REDACTED_SECRET]", text)
    text = BEARER_RE.sub("Bearer [REDACTED_TOKEN]", text)

    if sensitive is not None:
        patterns = (
            list(getattr(sensitive, "people", set()))
            + list(getattr(sensitive, "numbers", set()))
            + list(getattr(sensitive, "phrases", set()))
        )
        for item in sorted(
            (str(p) for p in patterns if str(p).strip()),
            key=len,
            reverse=True,
        ):
            text = re.sub(
                re.escape(item),
                "[REDACTED_RESTRICTED_DATA]",
                text,
                flags=re.IGNORECASE,
            )

    return text


def redact_value(value: Any, sensitive: Any = None) -> Any:
    """Recursively redact strings in dictionaries and collections."""
    if isinstance(value, str):
        return redact_text(value, sensitive)
    if isinstance(value, dict):
        return {
            str(key): redact_value(item, sensitive)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_value(item, sensitive) for item in value]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return redact_text(str(value), sensitive)


def new_run_id() -> str:
    return uuid4().hex


def append_run_record(logs_dir: Path, record: dict[str, Any]) -> Path:
    """Append one complete, already-redacted run record to runs.jsonl."""
    logs_dir = Path(logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = logs_dir / "runs.jsonl"

    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    return path


def make_run_record(
    *,
    run_id: str,
    user_input: str,
    status: str,
    started_at: str,
    latency_ms: float,
    tools_called: list[str] | None = None,
    task_id: str | None = None,
    estimated_cost_usd: float | None = None,
    guardrail_interventions: list[dict[str, Any]] | None = None,
    hitl_decision: str | None = None,
    failure_reason: str | None = None,
    final_output: str | None = None,
    sensitive: Any = None,
) -> dict[str, Any]:
    """Build a consistently shaped, redacted run record."""
    return redact_value(
        {
            "run_id": run_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "started_at": started_at,
            "user_input": user_input,
            "task_id": task_id,
            "status": status,
            "tools_called": tools_called or [],
            "latency_ms": round(latency_ms, 1),
            "estimated_cost_usd": estimated_cost_usd,
            "guardrail_interventions": guardrail_interventions or [],
            "hitl_decision": hitl_decision,
            "failure_reason": failure_reason,
            "final_output": final_output,
        },
        sensitive,
    )
