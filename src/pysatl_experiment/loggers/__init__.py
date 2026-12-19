"""Logging configuration, handlers, formatters, and worker log forwarding.

This module provides the central logging configuration used throughout
PySatl. It exposes the default logging configuration and the
``setup_logging()`` entry point used during application startup, plus
``setup_exception_logging()`` routing uncaught exceptions into the
logging system.

Worker processes do not inherit the parent's handlers; use
``WorkerLogListener`` together with ``configure_worker_logging`` to
forward worker records to the parent's handlers (see
``pysatl_experiment.loggers.multiprocessing``).
"""

import logging
import logging.config
import sys
from copy import deepcopy
from types import TracebackType
from typing import Any

from pysatl_experiment.loggers.context import ExperimentContextAdapter
from pysatl_experiment.loggers.json_formatter import JsonFormatter
from pysatl_experiment.loggers.multiprocessing import WorkerLogListener, configure_worker_logging


__all__ = [
    "ExperimentContextAdapter",
    "JsonFormatter",
    "LOGFORMAT",
    "LOGGING_CONFIG",
    "WorkerLogListener",
    "configure_worker_logging",
    "setup_exception_logging",
    "setup_logging",
]


logger = logging.getLogger(__name__)
LOGFORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

LOGGING_CONFIG: dict[str, Any] = {
    "version": 1,
    # Keep loggers created before setup (e.g. at module import time)
    # enabled; dictConfig disables them otherwise.
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": LOGFORMAT},
        # File logs are machine-readable JSON so they can be consumed by
        # aggregation pipelines; the console keeps the human format.
        "json": {
            "class": "pysatl_experiment.loggers.json_formatter.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "pysatl_experiment.loggers.rich_handler.FtRichHandler",
        }
    },
    "root": {
        "handlers": ["console"],
    },
    # Keep noisy third-party loggers at WARNING even when the root level
    # is lowered (e.g. via --log-level DEBUG).
    "loggers": {
        "matplotlib": {"level": "WARNING"},
        "PIL": {"level": "WARNING"},
        "numexpr": {"level": "WARNING"},
    },
}


def setup_logging(config: dict[str, Any] | None, level: int | str | None = None, filename: str | None = None) -> None:
    """
    Perform complete logging initialization.

    Applies logging configuration, registers required handlers and
    configures verbosity levels.

    The base configuration is taken from the ``log_config`` key of the
    application configuration when present, otherwise the built-in
    default configuration is used. When ``filename`` is given, a
    rotating file handler is added on top of the base configuration.

    Parameters
    ----------
    config : dict or None
        Application configuration mapping; ``log_config`` overrides the
        built-in default when present.
    level : int or str or None, optional
        Log level. Applied both to handlers and to the root logger so
        that records of the requested verbosity actually pass filtering.
        An explicit ``logging.NOTSET`` (0) is honored and clears the root
        level instead of being skipped as a falsy value.
    filename : str or None, optional
        Log file name.

    Notes
    -----
    This function should be executed after application configuration
    has been fully loaded.
    """
    log_config = deepcopy((config or {}).get("log_config") or LOGGING_CONFIG)

    if filename:
        handlers = log_config.setdefault("handlers", {})
        file_handler: dict[str, Any] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": filename,
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
        }
        # File logs default to the JSON formatter when it is defined; fall
        # back to the standard formatter for user-supplied configurations.
        formatters = log_config.get("formatters", {})
        if "json" in formatters:
            file_handler["formatter"] = "json"
        elif "standard" in formatters:
            file_handler["formatter"] = "standard"
        handlers["file"] = file_handler
        log_config.setdefault("root", {}).setdefault("handlers", []).append("file")

    if level is not None:
        handlers = log_config.get("handlers")
        if isinstance(handlers, dict):
            for handler in handlers.values():
                handler["level"] = level
        log_config.setdefault("root", {})["level"] = level

    logging.config.dictConfig(log_config)


def setup_exception_logging() -> None:
    """
    Route uncaught exceptions into the logging system.

    Installs a ``sys.excepthook`` that logs uncaught exceptions at
    CRITICAL level with a full traceback, so crashes leave a trace in
    configured log destinations (e.g. the log file) instead of only
    appearing on stderr.

    Notes
    -----
    ``KeyboardInterrupt`` is still delegated to the default hook so
    that interactive interruption keeps its standard behavior.
    """
    exception_logger = logging.getLogger("pysatl_experiment")

    def _log_uncaught_exception(
        exc_type: type[BaseException], exc_value: BaseException, exc_traceback: TracebackType | None
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        exception_logger.critical(
            "Uncaught exception",
            exc_info=(exc_type, exc_value, exc_traceback),
        )

    sys.excepthook = _log_uncaught_exception
