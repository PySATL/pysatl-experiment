"""One sample and all requested repeats for one criterion in a session."""

from dataclasses import dataclass

from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


@dataclass(frozen=True)
class StatisticMeasurementWork:
    """Carry immutable observations and logical timing identities across processes."""

    sample: GeneratedSample
    criterion_spec: ResolvedCriterionSpec
    measurement_id: str
    process_run: int
    repeats: tuple[int, ...]
