"""Read immutable library results selected by experiment-owned references."""

from collections.abc import Iterator
from decimal import Decimal

from pysatl_experiment.persistence.abstract_critical_value_reference_dao import AbstractCriticalValueReferenceDAO
from pysatl_experiment.persistence.models.critical_value_result_reference import CriticalValueResultReference
from pysatl_experiment.service.abstract_critical_value_service import AbstractCriticalValueService
from pysatl_experiment.types.critical_value.critical_value_estimate import CriticalValueEstimate
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.planning.critical_value_report_task import CriticalValueReportTask


class CriticalValueResultReader:
    """Resolve ownership links without loading source samples or the live catalog."""

    def __init__(
        self, references: AbstractCriticalValueReferenceDAO, calculations: AbstractCriticalValueService
    ) -> None:
        self._references, self._calculations = references, calculations

    def read(self, series: CriticalValueSeries, level: Decimal) -> CriticalValueEstimate:
        """Require a reference to the exact planned work and requested significance level."""
        reference = self._references.read(
            series.samples.experiment_name, CriticalValueResultReference.key_for(series, level)
        )
        if reference is None:
            raise ValueError("Missing saved critical-value reference")
        return self._calculations.read(reference.calculation_id, series, level)

    def iterate(self, task: CriticalValueReportTask) -> Iterator[CriticalValueEstimate]:
        """Read only explicitly selected archived results one estimate at a time."""
        for series in task.series:
            if series.samples.experiment_name != task.experiment_name:
                raise ValueError("Report series belongs to another experiment")
            for level in task.significance_levels:
                yield self.read(series, level)
