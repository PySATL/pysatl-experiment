"""One interval of missing measured blocks within a process session."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


@dataclass(frozen=True)
class TimeComplexityMeasurementAssignment:
    """Measure the selected sample interval for one criterion and repeat.

    results specifies exact process_run and repeat_index values. Repeated
    assignments for a sample share the session's warmup and criterion state
    policy rather than creating a process for every measured block.
    """

    results: TimeComplexityResultQuery
    criterion_spec: ResolvedCriterionSpec
