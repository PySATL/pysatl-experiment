"""One criterion and one sample size for the fixed-quantile estimator."""

from dataclasses import dataclass

from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class PValueTask(ExperimentTask):
    """Describe reproducible inputs without materializing random samples."""

    experiment_name: str
    point_id: str
    criterion: ResolvedCriterionSpec
    hypothesis: ResolvedGeneratorSpec
    distribution: ResolvedGeneratorSpec
    sample_size: int
    samples_count: int
    seed: int
    tail: AlternativeDirection
