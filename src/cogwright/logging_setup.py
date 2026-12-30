"""Structured logging on stderr, so stdout stays a machine-readable answer.

The CLI writes its answer to stdout and its diagnostics to stderr. Keeping the two
apart is what lets `cogwright customer list --json | jq` work while `--log-level
debug` is on.
"""

from __future__ import annotations

import logging
import sys
from typing import cast

import structlog

_CONFIGURED = False


def configure(level: str = "info") -> None:
    """Route structlog and the standard library through one stderr handler."""
    global _CONFIGURED
    numeric = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(numeric)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.KeyValueRenderer(key_order=["event", "level", "timestamp"]),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )
    _CONFIGURED = True


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """A logger that is safe to use before `configure` has run."""
    if not _CONFIGURED:
        configure()
    return cast("structlog.stdlib.BoundLogger", structlog.get_logger(name))
