from __future__ import annotations

import logging
import re
from typing import Any

import structlog

SECRET_PATTERNS = [
    re.compile(r"(sk-[a-zA-Z0-9\-_]{12,})"),
    re.compile(r"(ghp_[a-zA-Z0-9]{12,})"),
    re.compile(r"(github_pat_[a-zA-Z0-9_]{12,})"),
    re.compile(r"(Bearer\s+[a-zA-Z0-9\-_\.]{16,})"),
]


def redact_secrets(value: Any) -> Any:
    if isinstance(value, str):
        out = value
        for pat in SECRET_PATTERNS:
            out = pat.sub("[REDACTED]", out)
        return out
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for k, v in value.items():
            lower_k = k.lower()
            if any(s in lower_k for s in ("api_key", "secret", "password", "token", "authorization")):
                redacted[k] = "[REDACTED]" if v else v
            else:
                redacted[k] = redact_secrets(v)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def _redact_processor(_logger: Any, _method_name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    return redact_secrets(event_dict)


def configure_logging(debug: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(message)s",
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            _redact_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.DEBUG if debug else logging.INFO
        ),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "devflow"):
    return structlog.get_logger(name)
