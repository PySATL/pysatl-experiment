"""Durable power aggregates and experiment-owned calibration snapshots."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_result import PowerResult


class AbstractPowerResultDAO(ABC):
    """Keep immutable progress isolated by experiment; never delete the shared catalog."""

    @abstractmethod
    def read_calibration(self, experiment_name: str, calibration_id: str) -> PowerCalibration | None:
        """Read a previously fixed critical area."""

    @abstractmethod
    def write_calibrations(self, experiment_name: str, items: Sequence[PowerCalibration]) -> None:
        """Atomically save a batch; identical retries are allowed, conflicts fail."""

    @abstractmethod
    def read(self, experiment_name: str, result_id: str) -> PowerResult | None:
        """Read the completed aggregate for an exact work identity."""

    @abstractmethod
    def write_batch(self, items: Sequence[PowerResult]) -> None:
        """Atomically save bounded aggregate batches with conflict detection."""

    @abstractmethod
    def delete(self, experiment_name: str) -> None:
        """Delete aggregates and calibration snapshots owned by this experiment."""
