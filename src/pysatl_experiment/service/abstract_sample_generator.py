"""Contract for generating numeric observations independently of persistence."""

from abc import ABC, abstractmethod

from numpy.random import Generator

from pysatl_experiment.types.sample import Sample


class AbstractSampleGenerator(ABC):
    """Generate samples using only the explicitly supplied random state.

    Implementations must not let previous calls, global RNG state, or execution
    order affect results. Instances used in process workers must support pickle.
    """

    @abstractmethod
    def generate(self, size: int, random_state: Generator) -> Sample:
        """Return exactly size finite observations; size must be a positive integer."""
