"""Local trace artifacts with privacy-aware redaction."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .run_logging import redact_value

MAX_FIELD_CHARS = 2000


def _clip(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= MAX_FIELD_CHARS else text[:MAX_FIELD_CHARS] + "...[truncated]"


class LocalTraceHandler(BaseCallbackHandler):
    """Record LLM calls, tool calls, approval events, and errors safely."""

    def __init__(
        self,
        traces_dir: Path,
        label: str = "run",
        metadata: dict[str, Any] | None = None,
        sensitive: Any = None,
    ):
        self.traces_dir = Path(traces_dir)
        self.trace_id = uuid.uuid4().hex[:12]
        self.run_id = self.trace_id
        self.label = label
        self.sensitive = sensitive
        self.metadata = redact_value(metadata or {}, sensitive)
        self.started_at = datetime.now(timezone.utc).isoformat()
        self._t0 = time.perf_counter()
        self._open: dict[str, dict[str, Any]] = {}
        self.spans: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []

    def _safe_clip(self, value: Any) -> str:
        return _clip(redact_value(value, self.sensitive))

    def record_event(self, event: str, **fields: Any) -> None:
        self.events.append({
            "event": event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **redact_value(fields, self.sensitive),
        })

    def _start(self, run_id, kind: str, name: str, inputs: Any) -> None:
        self._open[str(run_id)] = {
            "kind": kind,
            "name": self._safe_clip(name),
            "inputs": self._safe_clip(inputs),
            "_t": time.perf_counter(),
        }

    def _end(self, run_id, outputs: Any = None, error: BaseException | None = None) -> None:
        span = self._open.pop(str(run_id), None)
        if span is None:
            return

        span["duration_ms"] = round(
            (time.perf_counter() - span.pop("_t")) * 1000,
            1,
        )
        span["status"] = "error" if error else "ok"
        span["outputs"] = self._safe_clip(outputs) if outputs is not None else None

        if error:
            # Exception text can contain request data or credentials.
            span["error"] = self._safe_clip(type(error).__name__)

        self.spans.append(span)

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name") or "chat_model"
        self._start(
            run_id,
            "llm",
            name,
            [[m.content for m in batch] for batch in messages][-1:],
        )

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage = (response.llm_output or {}).get("token_usage")
        text = response.generations[0][0].text if response.generations else ""
        self._end(run_id, {"text": text, "token_usage": usage})

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._end(run_id, error=error)

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self._start(
            run_id,
            "tool",
            (serialized or {}).get("name", "tool"),
            input_str,
        )

    def on_tool_end(self, output, *, run_id, **kwargs):
        self._end(run_id, getattr(output, "content", output))

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._end(run_id, error=error)

    def to_dict(self) -> dict[str, Any]:
        return redact_value({
            "trace_id": self.trace_id,
            "run_id": self.run_id,
            "label": self.label,
            "started_at": self.started_at,
            "total_duration_ms": round(
                (time.perf_counter() - self._t0) * 1000,
                1,
            ),
            "metadata": self.metadata,
            "events": self.events,
            "spans": self.spans,
        }, self.sensitive)

    def flush(self) -> Path:
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        path = self.traces_dir / f"trace_{self.trace_id}.json"
        path.write_text(
            json.dumps(self.to_dict(), indent=2),
            encoding="utf-8",
        )
        return path
