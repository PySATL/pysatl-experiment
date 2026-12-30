"""Compose the default CLI application independently of command adapters."""

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from pysatl_experiment.factory.experiment_command_factory import ExperimentCommandFactory
from pysatl_experiment.factory.provider.experiment_provider_registry import ExperimentProviderRegistry
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_execution_history_reader_factory import (
    SQLAlchemyExecutionHistoryReaderFactory,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_execution_recovery_dao import SQLAlchemyExecutionRecoveryDAO
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.service.configuration.config_document_writer import ConfigDocumentWriter
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.configuration_document_service import ConfigurationDocumentService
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
        self._providers = providers

    def create(self, registry_path: Path) -> "CLIApplication":
        """Build replaceable services shared by CLI command adapters."""
        from pysatl_experiment.cli.cli_application import CLIApplication
        from pysatl_experiment.cli.interactive.configuration_wizard import ConfigurationWizard

        command_factory = ExperimentCommandFactory(
            registry_path, providers=self._providers, progress_factory=self._progress_factory
        )
        registry = command_factory.registry
        commands = command_factory.create()
        providers = command_factory.providers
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
            deletion=ExperimentDeletionFacade(registry, providers.create_deletion_handlers(), loader=self._loader),
            catalog=catalog,
            wizard=ConfigurationWizard(documents, providers.create_configuration_flows(), catalog, wizard_ui),
            commands_for_environment=command_factory.create,
        )
