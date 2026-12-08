"""Structured JSON logging with redaction. Never log post content, phone numbers, tokens or API bodies."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime

_PHONE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+")
_SECRETISH = re.compile(r"(?i)((?:api[_-]?key|token|password|secret|cookie)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]+")


def redact(text: str) -> str:
    text = _BEARER.sub(r"\1***", text)
    text = _SECRETISH.sub(r"\1***", text)
    return _PHONE.sub("<phone>", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "event": redact(record.getMessage()),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            data.update({k: redact(v) if isinstance(v, str) else v for k, v in extra.items()})
        if record.exc_info and record.exc_info[0] is not None:
            data["error_type"] = record.exc_info[0].__name__  # type only: messages may contain data
        return json.dumps(data, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    h = logging.StreamHandler(sys.stderr)
    h.setFormatter(JsonFormatter())
    root.addHandler(h)
    root.setLevel(level.upper())
    logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs full URLs at INFO
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.LoggerAdapter:
    return _Adapter(logging.getLogger(name), {})


class _Adapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        fields = kwargs.pop("fields", None) or {}
        kwargs["extra"] = {"fields": {**self.extra, **fields}}
        return msg, kwargs

    def bind(self, **fields) -> _Adapter:
        return _Adapter(self.logger, {**self.extra, **fields})
