"""Outcome of one explicit history repair."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionRecoveryResult:
    """Count recovered attempts and running attempts outside the verified scope."""

    recovered: int = 0
    skipped: int = 0
