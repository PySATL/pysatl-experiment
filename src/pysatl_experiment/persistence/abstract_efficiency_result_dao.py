"""Access stored efficiency estimates by experiment and result identifiers."""

from abc import ABC, abstractmethod
from collections.abc import Mapping

from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate


class AbstractEfficiencyResultDAO(ABC):
    """Persist efficiency results independently of source power storage."""

    @abstractmethod
    def read(self, experiment_name: str, result_id: str) -> EfficiencyEstimate | BahadurEstimate | None:
        """Read an exact estimate and its recorded input points."""

    @abstractmethod
    def write_batch(
        self,
        experiment_name: str,
        source_execution_id: int,
        estimates: Mapping[str, EfficiencyEstimate | BahadurEstimate],
    ) -> None:
        """Commit a batch of result identifiers and estimates."""

    @abstractmethod
    def delete(self, experiment_name: str) -> None:
        """Clear estimates and input checkpoints owned by this experiment."""
