"""Acquire experiment components and release their runtime resources."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from typing import Generic, TypeVar

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.persistence.abstract_experiment_execution_dao import AbstractExperimentExecutionDAO
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class AbstractExperimentRuntimeFactory(Generic[ConfigT], ABC):
    """Keep concrete storage creation outside generic lifecycle services."""

    @abstractmethod
    def open(self, config: ConfigT) -> AbstractContextManager[AbstractExperimentFactory[ConfigT]]:
        """Acquire configured components and always release resources on context exit."""

    @abstractmethod
    def open_history(self, config: ConfigT) -> AbstractContextManager[AbstractExperimentExecutionDAO]:
        """Acquire history independently before experiment initialization can fail."""
