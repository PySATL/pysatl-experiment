"""Immutable identity and display label for an aggregated timing curve."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TimeComplexityReportCurve:
    """Separate visual labels from the identity used to group sample sizes."""

    identity: tuple[str, str, str, str]
    label: str
    short_label: str = ""
