"""Contract for independently reusable Bahadur inputs."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.efficiency.p_value_point import PValuePoint


class AbstractPValueDAO(ABC):
    """Checkpoint completed Monte Carlo calculations per sample size."""

    @abstractmethod
    def read(self, experiment_name: str, point_id: str) -> PValuePoint | None:
        """Return a stored point, including one with no exceedances."""

    @abstractmethod
    def write(self, experiment_name: str, point_id: str, point: PValuePoint) -> None:
        """Persist a single completed point."""
