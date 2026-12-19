"""Replaceable rendering of bounded timing aggregates."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path

from pysatl_experiment.types.planning.time_complexity_report_task import TimeComplexityReportTask
from pysatl_experiment.types.reporting.time_complexity_report_curve import TimeComplexityReportCurve


class AbstractTimeComplexityReportRenderer(ABC):
    """Turn aggregate curves into an artifact without accessing measurement storage."""

    @abstractmethod
    def render(
        self,
        task: TimeComplexityReportTask,
        curves: Mapping[TimeComplexityReportCurve, tuple[tuple[int, float], ...]],
        *,
        execution_id: int | None = None,
    ) -> Path:
        """Render one template within the execution scope and return its output path."""
