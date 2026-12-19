"""Supply time-complexity commands, components, and permanent cleanup."""

import json
import platform
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from sqlalchemy import Table
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory
from pysatl_experiment.factory.provider.sql_alchemy_experiment_provider import SQLAlchemyExperimentProvider
from pysatl_experiment.factory.time_complexity_experiment_factory import TimeComplexityExperimentFactory
from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.models.time_complexity_result_orm import TimeComplexityResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_generated_sample_dao import SQLAlchemyGeneratedSampleDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_time_complexity_result_dao import (
    SQLAlchemyTimeComplexityResultDAO,
)
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_config_path_resolver import AbstractConfigPathResolver
from pysatl_experiment.service.configuration.time_complexity_config_parser import TimeComplexityConfigParser
from pysatl_experiment.service.planning.resolved_time_complexity_identity_service import (
    ResolvedTimeComplexityIdentityService,
)
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.types.configuration.time_complexity_experiment_config import TimeComplexityExperimentConfig


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class TimeComplexityExperimentProvider(SQLAlchemyExperimentProvider[TimeComplexityExperimentConfig]):
    """Share one environment identity and planner assembly across plan and run."""

    def __init__(
        self,
        *,
        measurement_environment: str | None = None,
        path_resolver: AbstractConfigPathResolver | None = None,
        deletion_handler: AbstractExperimentDeletionDAO | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        super().__init__(path_resolver=path_resolver, deletion_handler=deletion_handler, progress=progress)
        if measurement_environment is not None and not measurement_environment.strip():
            raise ValueError("Measurement environment must be nonempty")
        self._environment = measurement_environment or json.dumps(
            {
                "host": platform.node(),
                "platform": platform.platform(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "python": platform.python_version(),
            },
            sort_keys=True,
        )

    @property
    @override
    def kind(self) -> str:
        """Return the experiment kind."""
        return "time_complexity"

    @property
    def measurement_environment(self) -> str:
        """Return the environment shared by planning and measurement."""
        return self._environment

    @override
    def for_environment(self, environment_id: str | None) -> "TimeComplexityExperimentProvider":
        """Bind an override without mutating providers shared by applications."""
        if environment_id is None:
            return self
        return TimeComplexityExperimentProvider(
            measurement_environment=environment_id,
            path_resolver=self._path_resolver,
            deletion_handler=self._deletion_handler,
            progress=self._progress,
        )

    @override
    def create_config_parser(self) -> AbstractConfigParser[TimeComplexityExperimentConfig]:
        """Return structural validation without library discovery."""
        return TimeComplexityConfigParser()

    @override
    def storage_connection(self, config: TimeComplexityExperimentConfig) -> str:
        """Return this kind's configured storage connection."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Return timing results and samples in deletion order."""
        return (cast(Table, TimeComplexityResultORM.__table__), cast(Table, GeneratedSampleORM.__table__))

    @override
    def assemble(
        self, config: TimeComplexityExperimentConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[TimeComplexityExperimentConfig]:
        """Bind the same planner dependencies for inspection and execution."""
        generators, criteria = PysatlSampleGeneratorFactory(), PysatlCriterionFactory()
        return TimeComplexityExperimentFactory(
            atomic=sessions.atomic,
            sample_dao=SQLAlchemyGeneratedSampleDAO(sessions, missing_tables_empty=inspection),
            result_dao=SQLAlchemyTimeComplexityResultDAO(sessions, missing_tables_empty=inspection),
            batch_runner_factory=BatchRunnerFactory(),
            progress=self._progress,
            generator_factory=generators,
            criterion_factory=criteria,
            identity_service=ResolvedTimeComplexityIdentityService(
                generators, criterion_factory=criteria, measurement_environment=self._environment
            ),
        )

    @override
    @contextmanager
    def open_components(
        self, config: TimeComplexityExperimentConfig, sessions: SQLAlchemySessionManager
    ) -> Iterator[AbstractExperimentFactory[TimeComplexityExperimentConfig]]:
        """Reject unsupported concurrent measurements before executing steps."""
        if config.execute.measurement.concurrent_measurements != 1:
            raise ValueError("Concurrent measurements are not implemented; use concurrent_measurements=1")
        yield self.assemble(config, sessions)

    @override
    def create_configuration_flow(self) -> "AbstractConfigurationFlow":
        """Supply the interactive dialog for this experiment kind."""
        from pysatl_experiment.cli.interactive.flows.time_complexity_configuration_flow import (
            TimeComplexityConfigurationFlow,
        )

        return TimeComplexityConfigurationFlow()
