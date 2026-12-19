"""Immutable experiment source and calibration metadata for one sample size."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity


@dataclass(frozen=True)
class CriticalValueSeries:
    """Identify local statistics independently of the mutable shared catalog."""

    scenario_name: str
    samples: GeneratedSampleQuery
    criterion_spec: ResolvedCriterionSpec
    calibration: CalibrationIdentity
