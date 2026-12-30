"""Reusable SQLAlchemy resource scopes and command composition for providers."""

from abc import abstractmethod
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from copy import copy
from pathlib import Path
from typing import Generic, TypeVar, cast
from uuid import UUID

from sqlalchemy import Table
from sqlalchemy.engine import make_url
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.abstract_experiment_runtime_factory import AbstractExperimentRuntimeFactory
from pysatl_experiment.factory.provider.abstract_experiment_provider import AbstractExperimentProvider
from pysatl_experiment.factory.runtime.sql_alchemy_execution_history_factory import SQLAlchemyExecutionHistoryFactory
from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.abstract_experiment_execution_dao import AbstractExperimentExecutionDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_identity_orm import ExperimentIdentityORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_deletion_dao import SQLAlchemyExperimentDeletionDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_identity_dao import SQLAlchemyExperimentIdentityDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_inspection_session_factory import (
    SQLAlchemyInspectionSessionFactory,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_schema_manager import SQLAlchemySchemaManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_config_path_resolver import AbstractConfigPathResolver
from pysatl_experiment.service.abstract_experiment_command_handler import AbstractExperimentCommandHandler
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.experiment_config_service import ExperimentConfigService
from pysatl_experiment.service.execution.configured_experiment_command_handler import ConfiguredExperimentCommandHandler
from pysatl_experiment.service.execution.progress_experiment_executor import ProgressExperimentExecutor
from pysatl_experiment.service.execution.sequential_experiment_executor import SequentialExperimentExecutor
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.utils.resource_paths import get_experiment_templates_dir


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class SQLAlchemyExperimentProvider(
    AbstractExperimentProvider, AbstractExperimentRuntimeFactory[ConfigT], Generic[ConfigT]
):
    """Reuse lifecycle mechanics while each kind supplies its own component assembly.

    Subclasses declare their tables in foreign-key-safe deletion order. Identity
    is always deleted last. Shared catalog tables must never be included.
    """

    def __init__(
        self,
        *,
        path_resolver: AbstractConfigPathResolver | None = None,
        deletion_handler: AbstractExperimentDeletionDAO | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._path_resolver = path_resolver
        self._deletion_handler = deletion_handler

    @abstractmethod
    def create_config_parser(self) -> AbstractConfigParser[ConfigT]:
        """Return the kind's side-effect-free configuration parser."""

    @abstractmethod
    def storage_connection(self, config: ConfigT) -> str:
        """Extract storage without imposing a shared configuration schema."""

    @abstractmethod
    def owned_tables(self) -> Sequence[Table]:
        """Return kind-specific tables in deletion order."""

    @abstractmethod
    def assemble(
        self, config: ConfigT, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[ConfigT]:
        """Bind planning dependencies without creating computation resources."""

    @contextmanager
    def open_components(
        self, config: ConfigT, sessions: SQLAlchemySessionManager
    ) -> Iterator[AbstractExperimentFactory[ConfigT]]:
        """Acquire execution components; override for additional resource owners."""
        yield self.assemble(config, sessions)

    def for_environment(self, environment_id: str | None) -> "SQLAlchemyExperimentProvider[ConfigT]":
        """Return an environment-specific provider when the kind needs one."""
        return self

    def _tables(self) -> tuple[Table, ...]:
        return (
            cast(Table, ExecutionScopeORM.__table__),
            cast(Table, ExecutionStepORM.__table__),
            cast(Table, ExperimentExecutionORM.__table__),
            *self.owned_tables(),
            cast(Table, ExperimentIdentityORM.__table__),
        )

    @override
    @contextmanager
    def open(self, config: ConfigT) -> Iterator[AbstractExperimentFactory[ConfigT]]:
        """Initialize execution storage and release all resources on context exit."""
        url = make_url(self.storage_connection(config))
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        sessions = SQLAlchemySessionManager(url)
        try:
            SQLAlchemySchemaManager(sessions, self._tables()).create_schema()
            SQLAlchemyExperimentIdentityDAO(sessions).claim(config.experiment_name, config.experiment_type)
            with self.open_components(config, sessions) as factory:
                yield factory
        finally:
            sessions.close()

    @override
    def open_history(self, config: ConfigT) -> AbstractContextManager[AbstractExperimentExecutionDAO]:
        """Keep history independent of computation setup and resource disposal."""
        return SQLAlchemyExecutionHistoryFactory().open(self.storage_connection(config))

    @contextmanager
    def open_planner(self, config: ConfigT) -> Iterator[AbstractExperimentPlanner[ConfigT]]:
        """Inspect checkpoints without initializing storage or computation services."""
        with SQLAlchemyInspectionSessionFactory().open(
            self.storage_connection(config), tables=self._tables()
        ) as sessions:
            yield self.assemble(config, sessions, inspection=True).create_planner(config)

    def create_draft(self, name: str) -> RawConfig:
        """Load the packaged starter document; extensions may override its source."""
        values = ConfigLoader().load(get_experiment_templates_dir() / f"{self.kind}.json").raw.to_dict()
        values["experiment_name"] = name
        return RawConfig(values)

    @override
    def create_deletion_handler(self) -> AbstractExperimentDeletionDAO:
        """Describe complete cleanup without opening any runtime resources."""
        if self._deletion_handler is not None:
            return self._deletion_handler
        return SQLAlchemyExperimentDeletionDAO(
            self._tables(), identity_table=cast(Table, ExperimentIdentityORM.__table__)
        )

    @override
    def create_command_handler(
        self,
        registry: AbstractExperimentRegistryDAO,
        *,
        environment_id: str | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> AbstractExperimentCommandHandler:
        """Compose all command operations from this provider's typed components."""
        provider = copy(self.for_environment(environment_id))
        if progress is not None:
            provider._progress = progress
        parser = provider.create_config_parser()

        def registration_scope(config: ConfigT, source: Path) -> AbstractContextManager[UUID | None]:
            SQLAlchemyInspectionSessionFactory().validate(provider.storage_connection(config), provider._tables())
            return registry.execution(
                ExperimentRegistration(
                    config.experiment_name, config.experiment_type, source, provider.storage_connection(config)
                )
            )

        return ConfiguredExperimentCommandHandler(
            parser,
            provider,
            provider.open_planner,
            provider.storage_connection,
            provider.create_draft,
            registration_scope,
            configuration=ExperimentConfigService(parser, path_resolver=provider._path_resolver),
            executor=ProgressExperimentExecutor(SequentialExperimentExecutor(), observer=provider._progress),
        )
