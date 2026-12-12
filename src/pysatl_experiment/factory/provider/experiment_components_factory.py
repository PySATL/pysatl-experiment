"""Bind prepared components to the existing experiment execution contract."""

from collections.abc import Callable, Mapping
from typing import Generic, TypeVar

from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class ExperimentComponentsFactory(AbstractExperimentFactory[ConfigT], Generic[ConfigT]):
    """Adapt provider assembly without requiring a factory subclass per kind."""

    def __init__(
        self,
        parser: AbstractConfigParser[ConfigT],
        planner: AbstractExperimentPlanner[ConfigT],
        steps: Callable[[int | None], Mapping[str, AbstractExperimentStep]],
    ) -> None:
        self._parser, self._planner, self._steps = parser, planner, steps

    @override
    def create_config_parser(self) -> AbstractConfigParser[ConfigT]:
        """Return the provider's configuration parser."""
        return self._parser

    @override
    def create_planner(self, config: ConfigT) -> AbstractExperimentPlanner[ConfigT]:
        """Return the planner bound to the current resource scope."""
        return self._planner

    @override
    def create_steps(self, config: ConfigT, *, execution_id: int | None = None) -> Mapping[str, AbstractExperimentStep]:
        """Build execution steps only when requested by the execution lifecycle."""
        return self._steps(execution_id)
