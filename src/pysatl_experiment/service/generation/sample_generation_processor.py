"""Generate one persistable sample for an assigned logical key."""

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator


class SampleGenerationProcessor(AbstractItemProcessor[GeneratedSampleKey, GeneratedSample]):
    """Keep generation deterministic while leaving persistence in the caller."""

    def __init__(self, generator: IndexedSampleGenerator) -> None:
        self._generator = generator

    @override
    def process(self, item: GeneratedSampleKey) -> GeneratedSample:
        """Generate an indexed Sample only if the key belongs to this series."""
        if item.series_id != self._generator.series_id:
            raise GeneratorResolutionError("Sample key does not match the resolved generation series")
        return GeneratedSample(item, self._generator.generate(item.sample_size, item.sample_index))
