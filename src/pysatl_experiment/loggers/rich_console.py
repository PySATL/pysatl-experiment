"""
Rich console utilities for terminal output configuration.

This module provides helper functions for creating and configuring
Rich-based console instances used in logging and CLI output.

The module is primarily used by the logging subsystem to ensure
consistent colored output across different execution environments.

Notes
-----
Console width detection is environment-aware and falls back to a
safe default when terminal size cannot be determined.
"""

import os
import sys
from collections.abc import Callable
from datetime import datetime
from shutil import get_terminal_size
from typing import IO, Literal

from rich._null_file import NullFile
from rich.console import Console
from rich.style import Style
from rich.text import Text
from rich.theme import Theme
from typing_extensions import TypedDict, Unpack


#: Fixed console width used for environments without a real terminal
#: (test runners, notebooks) and as a fallback when the reported terminal
#: size is degenerate.
_DEFAULT_CONSOLE_WIDTH = 200

#: Fallback ``(columns, lines)`` pair handed to ``get_terminal_size`` when
#: the terminal does not report its size. A reported width of one column
#: signals that the fallback was used.
_TERMINAL_SIZE_FALLBACK = (1, 24)


def console_width() -> int | None:
    """Use a positive configured log width or fall back to terminal detection.

    Return None to let Rich size a real terminal automatically. Use a fixed
    fallback in notebooks, under pytest and when terminal size is unavailable.
    """
    configured = os.getenv("PYSATL_EXPERIMENT_CONSOLE_WIDTH")
    if configured is not None:
        try:
            width = int(configured)
        except ValueError:
            pass  # Invalid settings must not prevent logging during startup.
        else:
            if width > 0:
                return width

    if "pytest" in sys.modules or "ipykernel" in sys.modules:
        return _DEFAULT_CONSOLE_WIDTH

    columns, _ = get_terminal_size(_TERMINAL_SIZE_FALLBACK)
    return None if columns > 1 else _DEFAULT_CONSOLE_WIDTH


def console_has_output(console: Console) -> bool:
    """
    Check whether a console renders to a real output stream.

    Rich does not publicly export its ``NullFile`` sentinel (returned by
    ``Console.file`` when stdout/stderr are unavailable, e.g. under
    ``pythonw``), so the private import stays encapsulated in this
    module — the only place that needs to know about it.

    Parameters
    ----------
    console : Console
        Rich console to inspect.

    Returns
    -------
    bool
        ``True`` when the console writes to a real stream, ``False``
        when writes would be discarded.
    """
    return not isinstance(console.file, NullFile)


class _ConsoleOptions(TypedDict, total=False):
    """Supported public Rich console keyword arguments."""

    color_system: Literal["auto", "standard", "256", "truecolor", "windows"] | None
    force_terminal: bool | None
    force_jupyter: bool | None
    force_interactive: bool | None
    soft_wrap: bool
    theme: Theme | None
    stderr: bool
    file: IO[str] | None
    quiet: bool
    width: int | None
    height: int | None
    style: str | Style | None
    no_color: bool | None
    tab_size: int
    record: bool
    markup: bool
    emoji: bool
    emoji_variant: Literal["emoji", "text"] | None
    highlight: bool
    log_time: bool
    log_path: bool
    log_time_format: str | Callable[[datetime], Text]
    highlighter: Callable[[str | Text], Text] | None
    legacy_windows: bool | None
    safe_box: bool
    get_datetime: Callable[[], datetime] | None
    get_time: Callable[[], float] | None


def get_rich_console(**kwargs: Unpack[_ConsoleOptions]) -> Console:
    """
    Create a configured Rich Console instance.

    This factory function creates a Rich Console with a predefined
    width configuration suitable for logging and CLI output.

    Parameters
    ----------
    **kwargs
        Additional keyword arguments passed directly to
        ``rich.console.Console``.

    Returns
    -------
    Console
        Configured Rich Console instance.

    Notes
    -----
    If no width is provided explicitly, the function uses the value
    returned by ``console_width()``.
    """
    if "width" not in kwargs:
        kwargs["width"] = console_width()
    return Console(**kwargs)
