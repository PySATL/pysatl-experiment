"""Generated observations and their ground truth."""

from dataclasses import dataclass

from pysatl_experiment.persistence.models.generated_sample import GeneratedSample


@dataclass(frozen=True)
class LabelledSample(GeneratedSample):
    """Keep effective parameters and the independent observation seed."""

    distribution_type: str
    parameters: tuple[tuple[str, float], ...]
    sample_seed: int
