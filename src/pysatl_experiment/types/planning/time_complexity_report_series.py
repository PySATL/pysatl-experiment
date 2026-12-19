"""Result selectors and labels for one configured benchmark series."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


@dataclass(frozen=True)
class TimeComplexityReportSeries:
    """Preserve scenario labels even when scenarios reuse the same samples."""

    scenario_name: str
    hypothesis: str
    distribution: DistributionConfig
    criterion: CriterionConfig
    results: TimeComplexityResultQuery
    criterion_spec: ResolvedCriterionSpec
