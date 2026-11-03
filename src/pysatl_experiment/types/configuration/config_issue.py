"""Structured configuration validation issues."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ConfigIssue:
    """Describe one invalid field with a machine-readable path and code."""

    path: tuple[str | int, ...]
    code: str
    message: str

    def __str__(self) -> str:
        """Format the field path for command-line diagnostics."""
        location = ""
        for part in self.path:
            location += f"[{part}]" if isinstance(part, int) else ("." if location else "") + part
        return f"{location or '$'}: {self.message}"
