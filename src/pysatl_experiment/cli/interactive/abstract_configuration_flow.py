"""Extension contract for experiment-specific configuration dialogs."""

from abc import ABC, abstractmethod
from collections.abc import Mapping

from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class AbstractConfigurationFlow(ABC):
    """Describe editable sections without imposing a common experiment schema."""

    @property
    @abstractmethod
    def sections(self) -> Mapping[str, str]:
        """Return section identifiers and their user-facing labels in display order."""

    @abstractmethod
    def edit(
        self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
    ) -> None:
        """Edit a source section without saving files or initializing a runtime."""
