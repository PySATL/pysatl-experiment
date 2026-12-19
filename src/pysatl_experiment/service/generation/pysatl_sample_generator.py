"""Adapt a pysatl-criterion generator to the framework Sample contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from numpy.random import Generator
from typing_extensions import override

from pysatl_experiment.exception.sample_generation_error import SampleGenerationError
from pysatl_experiment.service.abstract_sample_generator import AbstractSampleGenerator
from pysatl_experiment.types.sample import Sample


if TYPE_CHECKING:
    from pysatl_criterion.generator.model import AbstractRVSGenerator


class PysatlSampleGenerator(AbstractSampleGenerator):
    """Convert real numeric library output into validated read-only float64 samples."""

    def __init__(self, generator: AbstractRVSGenerator) -> None:
        self._generator = generator

    @override
    def generate(self, size: int, random_state: Generator) -> Sample:
        """Generate one sample without reading or changing global RNG state."""
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError("size must be a positive integer")
        try:
            values = np.asarray(self._generator.generate(size, random_state=random_state))
            if values.shape != (size,):
                raise ValueError(f"Generator returned shape {values.shape}, expected ({size},)")
            if values.dtype.kind not in "fiu":
                raise ValueError("Generator must return real numeric observations")
            return Sample(np.asarray(values, dtype=np.float64))
        except (ValueError, TypeError, OverflowError, FloatingPointError) as error:
            raise SampleGenerationError("Generator failed to produce a valid sample") from error
