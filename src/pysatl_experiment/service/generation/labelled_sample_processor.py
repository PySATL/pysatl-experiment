"""Reproducible parameter and observation draws for training data."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

from numpy.random import PCG64, Generator, SeedSequence
from typing_extensions import override

from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.types.planning.labelled_generation_task import LabelledGenerationTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


class LabelledSampleProcessor(AbstractItemProcessor[GeneratedSampleKey, LabelledSample]):
    """Use independent random streams that do not depend on batch or worker order."""

    def __init__(self, task: LabelledGenerationTask, generators: AbstractSampleGeneratorFactory) -> None:
        self._task = task
        self._generators = generators

    @override
    def process(self, item: GeneratedSampleKey) -> LabelledSample:
        """Draw parameters and record the exact seed passed to the generator."""
        if item.series_id != self._task.samples.series_id:
            raise ValueError("Unexpected generation series")
        digest = hashlib.sha256(item.series_id.encode()).digest()
        sequence = SeedSequence([int.from_bytes(digest, "little"), item.sample_size, item.sample_index])
        parameter_stream, observation_stream = sequence.spawn(2)
        rng = Generator(PCG64(parameter_stream))
        params = dict(self._task.generator_spec.parameters)
        for name, low, high in self._task.intervals:
            params[name] = float(rng.uniform(low, high))
        spec = replace(self._task.generator_spec, parameters=tuple(params.items()))
        seed = int(Generator(PCG64(observation_stream)).integers(0, 2**63))
        sample = self._generators.create(spec).generate(item.sample_size, Generator(PCG64(seed)))
        return LabelledSample(item, sample, spec.distribution_type, spec.parameters, seed)
