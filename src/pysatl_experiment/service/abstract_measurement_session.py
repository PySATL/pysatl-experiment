"""Execute a bounded stream of work within an isolated measurement session."""

from abc import ABC, abstractmethod
from collections.abc import Generator

from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.measurement.statistic_measurement_work import StatisticMeasurementWork


class AbstractMeasurementSession(ABC):
    """Own execution resources; the caller owns the reader and result writer."""

    @abstractmethod
    def iterate_results(
        self, reader: AbstractItemReader[StatisticMeasurementWork], measurement: MeasurementConfig
    ) -> Generator[TimeComplexityResult, None, None]:
        """Release resources on exhaustion, failure, or explicit iterator close."""
