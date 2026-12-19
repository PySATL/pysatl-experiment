"""Component supply contract for experiment factories."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Generic, TypeVar

from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class AbstractExperimentFactory(Generic[ConfigT], ABC):
    """Assemble configuration, planning, and execution components for a family."""

    @abstractmethod
    def create_config_parser(self) -> AbstractConfigParser[ConfigT]:
        """Return the parser for this experiment family."""

    @abstractmethod
    def create_planner(self, config: ConfigT) -> AbstractExperimentPlanner[ConfigT]:
        """Create a planner with read access to configured persistence."""

    @abstractmethod
    def create_steps(self, config: ConfigT, *, execution_id: int | None = None) -> Mapping[str, AbstractExperimentStep]:
        """Create available steps keyed by identifiers used in plan items.

        The planner determines which steps run and their order. Implementations
        assemble DAO dependencies without sharing an open session across steps.
        The lifecycle identifier scopes report artifacts to their history entry;
        standalone callers may omit it to allocate a fresh artifact scope.
        """
