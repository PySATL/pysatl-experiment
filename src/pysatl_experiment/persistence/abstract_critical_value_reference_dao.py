"""Experiment-owned references to externally persisted critical-value calculations."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.persistence.models.critical_value_result_reference import CriticalValueResultReference


class AbstractCriticalValueReferenceDAO(ABC):
    """Keep ownership separate from shared distributions and numerical results."""

    @abstractmethod
    def read(self, experiment_name: str, work_id: str) -> CriticalValueResultReference | None:
        """Read the frozen result reference for exact planned work."""

    @abstractmethod
    def write_batch(self, items: Sequence[CriticalValueResultReference]) -> None:
        """Atomically save immutable references; identical retries are allowed."""

    @abstractmethod
    def delete(self, experiment_name: str) -> None:
        """Delete references without removing shared library calculations."""
