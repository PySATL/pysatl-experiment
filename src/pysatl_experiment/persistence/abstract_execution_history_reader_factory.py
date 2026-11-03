"""Acquire existing execution history independently of computation resources."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader


class AbstractExecutionHistoryReaderFactory(ABC):
    """Read history without starting executions or creating schemas."""

    @abstractmethod
    def open(self, connection: str) -> AbstractContextManager[AbstractExperimentExecutionReader]:
        """Open existing history or expose an empty history when absent."""
