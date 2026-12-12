"""One alternative sample range and its corresponding null calibration identity."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


@dataclass(frozen=True)
class PowerSeries:
    """Keep alternative observations separate from null calibration metadata."""

    scenario_name: str
    samples: GeneratedSampleQuery
    criterion_spec: ResolvedCriterionSpec
    calibration: CalibrationIdentity
    null_generator: ResolvedGeneratorSpec
    alternative_generator: ResolvedGeneratorSpec
