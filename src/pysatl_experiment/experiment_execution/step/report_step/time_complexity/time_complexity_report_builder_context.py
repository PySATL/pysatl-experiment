"""Prepared data and output settings for a time complexity report."""

from dataclasses import dataclass
from pathlib import Path

from pysatl_experiment.persistence.models.time_complexity import TimeComplexityModel
from pysatl_experiment.persistence.validation import require_nonempty_name
from pysatl_experiment.types import ReportMode


@dataclass(frozen=True, slots=True)
class TimeComplexityReportBuilderContext:
    """Carry loaded results without retaining a storage connection or iterator."""

    report_name: str
    report_mode: ReportMode
    results_path: Path
    template_path: Path
    data: tuple[TimeComplexityModel, ...]

    def __post_init__(self) -> None:
        """Freeze the collection of results without copying measurement arrays."""
        require_nonempty_name(self.report_name, "report_name")
        object.__setattr__(self, "data", tuple(self.data))
