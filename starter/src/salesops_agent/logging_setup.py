"""Structured (JSON lines) logging to logs/salesops.jsonl plus human-readable console output."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from .config import Settings

LOG_FILENAME = "salesops.jsonl"
_RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        payload.update({k: v for k, v in record.__dict__.items() if k not in _RESERVED})
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging(settings: Settings) -> logging.Logger:
    settings.ensure_dirs()
    logger = logging.getLogger("salesops")
    logger.setLevel(settings.log_level)
    logger.propagate = False
    if not logger.handlers:  # idempotent
        file_handler = logging.FileHandler(settings.logs_dir / LOG_FILENAME, encoding="utf-8")
        file_handler.setFormatter(JsonFormatter())
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(file_handler)
        logger.addHandler(console)
    return logger
