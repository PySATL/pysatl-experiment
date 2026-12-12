"""Detached generated sample data."""

from dataclasses import dataclass

from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.types.sample import Sample


@dataclass(frozen=True)
class GeneratedSample:
    """Store one numeric sample with a stable logical identity."""

    key: GeneratedSampleKey
    sample: Sample

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        if self.sample.size != self.key.sample_size:
            raise ValueError("Sample length must equal sample_size")
