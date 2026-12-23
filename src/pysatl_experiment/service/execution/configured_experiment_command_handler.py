"""Adapt typed parsers and resource factories to common command operations."""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import TYPE_CHECKING, Generic, TypeVar
from uuid import UUID

from typing_extensions import override

from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_command_handler import AbstractExperimentCommandHandler
from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.configuration.experiment_config_service import ExperimentConfigService
from pysatl_experiment.service.execution.configured_experiment_runner import ConfiguredExperimentRunner
from pysatl_experiment.service.execution.sequential_experiment_executor import SequentialExperimentExecutor
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.types.execution.experiment_run_result import ExperimentRunResult
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_experiment_runtime_factory import AbstractExperimentRuntimeFactory


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class ConfiguredExperimentCommandHandler(AbstractExperimentCommandHandler, Generic[ConfigT]):
    """Keep experiment-specific dependencies out of generic command dispatch."""

    def __init__(
        self,
        parser: AbstractConfigParser[ConfigT],
        runtime: AbstractExperimentRuntimeFactory[ConfigT],
        planning: Callable[[ConfigT], AbstractContextManager[AbstractExperimentPlanner[ConfigT]]],
        storage: Callable[[ConfigT], str],
        draft: Callable[[str], RawConfig],
        registration_scope: Callable[[ConfigT, Path], AbstractContextManager[UUID | None]],
        *,
        configuration: ExperimentConfigService[ConfigT] | None = None,
        executor: AbstractExperimentExecutor | None = None,
    ) -> None:
        self._configuration = configuration if configuration is not None else ExperimentConfigService(parser)
        self._runner = ConfiguredExperimentRunner(
            parser,
            runtime,
            executor if executor is not None else SequentialExperimentExecutor(),
            registration_scope=registration_scope,
            configuration=self._configuration,
        )
        self._planning, self._storage, self._draft = planning, storage, draft

    @override
    def validate(self, loaded: LoadedConfig) -> ConfigT:
        """Validate normalized settings without acquiring computation resources."""
        return self._configuration.parse(loaded)

    @override
    def run(self, loaded: LoadedConfig) -> ExperimentRunResult:
        """Execute through the existing lifecycle, registration, and history mechanism."""
        logging.getLogger(__name__).info("Running experiment from %s", loaded.source_path)
        return self._runner.run(loaded)

    @override
    def plan(self, loaded: LoadedConfig) -> ExperimentPlan:
        """Inspect checkpoints through a separately supplied planning resource scope."""
        logging.getLogger(__name__).info("Inspecting plan for %s", loaded.source_path)
        config = self.validate(loaded)
        with self._planning(config) as planner:
            return planner.plan(config)

    @override
    def registration(self, loaded: LoadedConfig) -> ExperimentRegistration:
        """Describe the validated experiment's storage and source location."""
        config = self.validate(loaded)
        return ExperimentRegistration(
            config.experiment_name, config.experiment_type, loaded.source_path, self._storage(config)
        )

    @override
    def draft(self, name: str) -> RawConfig:
        """Delegate starter configuration construction to the registered provider."""
        return self._draft(name)
