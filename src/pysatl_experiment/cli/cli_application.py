"""Dependencies supplied to command adapters by the composition root."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.service.configuration.configuration_document_service import ConfigurationDocumentService
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry
from pysatl_experiment.service.deletion.experiment_deletion_facade import ExperimentDeletionFacade
from pysatl_experiment.service.execution.execution_recovery_service import ExecutionRecoveryService
from pysatl_experiment.service.execution.experiment_inspection_service import ExperimentInspectionService
from pysatl_experiment.service.execution.experiment_registration_service import ExperimentRegistrationService


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.configuration_wizard import ConfigurationWizard


@dataclass(frozen=True)
class CLIApplication:
    """Bind replaceable command operations without a global service locator."""

    configuration: ConfigurationDocumentService
    registration: ExperimentRegistrationService
    commands: ExperimentCommandRegistry
    inspection: ExperimentInspectionService
    recovery: ExecutionRecoveryService
    deletion: ExperimentDeletionFacade
    catalog: AbstractComponentCatalog
    commands_for_environment: Callable[[str | None], ExperimentCommandRegistry]
    wizard: "ConfigurationWizard | None" = None
