"""Compose the default CLI application independently of command adapters."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from pysatl_experiment.factory.provider.default_experiment_providers import default_experiment_providers
from pysatl_experiment.factory.provider.experiment_provider_registry import ExperimentProviderRegistry
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_execution_history_reader_factory import (
    SQLAlchemyExecutionHistoryReaderFactory,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_execution_recovery_dao import SQLAlchemyExecutionRecoveryDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_lock import SQLAlchemyExperimentLock
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_registry_dao import SQLAlchemyExperimentRegistryDAO
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.service.configuration.config_document_writer import ConfigDocumentWriter
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.configuration_document_service import ConfigurationDocumentService
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry
from pysatl_experiment.service.configuration.pysatl_component_catalog import PysatlComponentCatalog
from pysatl_experiment.service.deletion.experiment_deletion_facade import ExperimentDeletionFacade
from pysatl_experiment.service.execution.execution_recovery_service import ExecutionRecoveryService
from pysatl_experiment.service.execution.experiment_inspection_service import ExperimentInspectionService
from pysatl_experiment.service.execution.experiment_registration_service import ExperimentRegistrationService
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.rich_progress_observer import RichProgressObserver


if TYPE_CHECKING:
    from pysatl_experiment.cli.cli_application import CLIApplication
    from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI


class CLIApplicationFactory:
    """Select persistence implementations and wire application services."""

    def __init__(
        self,
        *,
        loader: ConfigLoader | None = None,
        writer: ConfigDocumentWriter | None = None,
        providers: ExperimentProviderRegistry | None = None,
        wizard_ui: "AbstractWizardUI | None" = None,
        catalog: AbstractComponentCatalog | None = None,
        progress_factory: Callable[[], AbstractProgressObserver] = RichProgressObserver,
    ) -> None:
        self._catalog = catalog if catalog is not None else PysatlComponentCatalog()
        self._wizard_ui = wizard_ui
        self._loader = loader if loader is not None else ConfigLoader()
        self._writer = writer if writer is not None else ConfigDocumentWriter()
        self._progress_factory = progress_factory
        self._providers = providers if providers is not None else default_experiment_providers()

    def create(self, registry_path: Path) -> "CLIApplication":
        """Build replaceable services shared by CLI command adapters."""
        from pysatl_experiment.cli.cli_application import CLIApplication
        from pysatl_experiment.cli.interactive.configuration_wizard import ConfigurationWizard

        lock_directory = os.environ.get("PYSATL_EXPERIMENT_LOCK_DIRECTORY")
        lock = SQLAlchemyExperimentLock(Path(lock_directory)) if lock_directory is not None else None
        registry = SQLAlchemyExperimentRegistryDAO(registry_path, lock=lock)
        commands = self._providers.create_commands(registry, progress_factory=self._progress_factory)

        def commands_for_environment(environment_id: str | None) -> ExperimentCommandRegistry:
            return self._providers.create_commands(
                registry, environment_id=environment_id, progress_factory=self._progress_factory
            )

        documents = ConfigurationDocumentService(commands, self._loader, self._writer)
        catalog = self._catalog
        wizard_ui = self._wizard_ui
        if wizard_ui is None:
            from pysatl_experiment.cli.interactive.questionary_wizard_ui import QuestionaryWizardUI

            wizard_ui = QuestionaryWizardUI()
        return CLIApplication(
            configuration=documents,
            registration=ExperimentRegistrationService(registry, commands, loader=self._loader),
            commands=commands,
            recovery=ExecutionRecoveryService(registry, SQLAlchemyExecutionRecoveryDAO(), self._loader),
            inspection=ExperimentInspectionService(
                registry, SQLAlchemyExecutionHistoryReaderFactory(), loader=self._loader
            ),
            deletion=ExperimentDeletionFacade(
                registry, self._providers.create_deletion_handlers(), loader=self._loader
            ),
            catalog=catalog,
            wizard=ConfigurationWizard(documents, self._providers.create_configuration_flows(), catalog, wizard_ui),
            commands_for_environment=commands_for_environment,
        )
