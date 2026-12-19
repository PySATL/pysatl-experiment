"""Configuration source read errors."""

from pathlib import Path


class ConfigReadError(ValueError):
    """Retain source location for malformed or unreadable configuration files."""

    def __init__(
        self, message: str, *, source_path: Path | None = None, line: int | None = None, column: int | None = None
    ) -> None:
        self.source_path = source_path
        self.line = line
        self.column = column
        self.message = message
        location = str(source_path) if source_path is not None else "<document>"
        if line is not None:
            location += f":{line}:{column}"
        super().__init__(f"{location}: {message}")
