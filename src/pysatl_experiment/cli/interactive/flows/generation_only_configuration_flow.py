"""Interactive configuration for labelled samples."""

from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow
from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.cli.interactive.shared_configuration_sections import SharedConfigurationSections
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class GenerationOnlyConfigurationFlow(AbstractConfigurationFlow):
    """Collect generation settings and parameter rules."""

    @property
    @override
    def sections(self) -> Mapping[str, str]:
        """Return sections in the order used for a new configuration."""
        return {"general": "General", "generate": "Generation", "distribution": "Distribution"}

    @override
    def edit(
        self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
    ) -> None:
        """Edit one configuration section with the shared wizard controls."""
        fields = WizardFields(ui)
        shared = SharedConfigurationSections(fields, catalog)
        if section == "general":
            shared.general(draft)
        elif section == "generate":
            shared.generation(draft)
        elif section == "distribution":
            values = draft.mapping(section)
            name = fields.component("Distribution", catalog.generators(), str(values["distribution_type"]))
            current = values.get("distribution_params", {}) if name == values["distribution_type"] else {}
            ui.show('Use a number or {"type":"random_uniform","low":0,"high":1}.')
            values["distribution_type"] = name
            values["distribution_params"] = fields.parameters(fields.mapping(current))
            draft.values[section] = values
        else:
            raise ValueError(f"Unknown generation section {section!r}")
