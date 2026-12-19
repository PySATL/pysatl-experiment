"""Backend-independent statistic calculation."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.sample import Sample


class AbstractCriterion(ABC):
    """Calculate statistics with an instance owned by one execution worker.

    Repeated calls must be valid without resetting instance state. Implementations
    must preserve input observations. No timing, persistence, or planning belongs here.
    """

    @abstractmethod
    def execute_statistic(self, sample: Sample) -> float:
        """Calculate a statistic without modifying the sample."""
