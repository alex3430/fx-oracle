"""Structured logging configuration.

Uses a :class:`logging.handlers.RotatingFileHandler` for persistent logs
(``logs/fx_oracle.log``) alongside a Rich console handler. All log records
are prefixed with a ``[component]`` marker taken from the logger name.
"""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from rich.logging import RichHandler

from fx_oracle.settings import LOG_DIR

LOG_FILE = LOG_DIR / "fx_oracle.log"
_CONFIGURED = False


class _ComponentFormatter(logging.Formatter):
    """Adds a ``[component]`` prefix based on logger name."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: D401
        component = record.name.replace("fx_oracle.", "")
        record.component = component
        return super().format(record)


def setup_logging(verbose: bool = False) -> None:
    """Configure root logger. Safe to call multiple times."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # remove default handlers
    for h in list(root.handlers):
        root.removeHandler(h)

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=1_048_576, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        _ComponentFormatter(
            fmt="%(asctime)s %(levelname)-7s [%(component)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    console_handler = RichHandler(
        show_time=True,
        show_level=True,
        show_path=False,
        markup=False,
        rich_tracebacks=True,
    )
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_handler.setFormatter(
        _ComponentFormatter(fmt="[%(component)s] %(message)s")
    )

    root.addHandler(file_handler)
    root.addHandler(console_handler)

    # Turn down some noisy third-party libs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Retrieve a namespaced logger."""
    return logging.getLogger(f"fx_oracle.{name}")


def log_file_path() -> Path:
    """Return the current log-file path (for footer display)."""
    return LOG_FILE
