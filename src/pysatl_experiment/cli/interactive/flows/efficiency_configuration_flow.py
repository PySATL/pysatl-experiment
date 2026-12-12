"""Interactive configuration for efficiency from persisted power results."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow
from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.cli.interactive.shared_configuration_sections import SharedConfigurationSections
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft
from pysatl_experiment.types.configuration.power_execution_config import PowerExecutionConfig


class EfficiencyConfigurationFlow(AbstractConfigurationFlow):
    """Collect the source experiment, fit settings, and report definitions."""

    @property
    @override
    def sections(self) -> Mapping[str, str]:
        """Return sections in the order used for a new configuration."""
        return {"general": "General", "source": "Power source and fit", "reports": "Reports"}

    @override
    def edit(
        self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
    ) -> None:
        """Edit one configuration section with the shared wizard controls."""
        fields = WizardFields(ui)
        shared = SharedConfigurationSections(fields, catalog)
        if section == "general":
            shared.general(draft)
        elif section == "reports":
            shared.reports(draft)
        elif section == "source":
            self._edit_source(draft, fields)
        else:
            raise ValueError(f"Unknown efficiency section {section!r}")

    @staticmethod
    def _edit_source(draft: ConfigurationDraft, fields: WizardFields) -> None:
        values = draft.values
        values["power_experiment"] = fields.text("Source power experiment", str(values["power_experiment"]))
        values["scenario"] = fields.text("Source scenario", str(values["scenario"]))
        levels = values["significance_levels"]
        if not isinstance(levels, list):
            raise ValueError("Significance levels must be a list")

        def parse_levels(text: str) -> list[JsonValue]:
            parts = [part.strip() for part in text.split(",")]
            try:
                PowerExecutionConfig.valid_levels([Decimal(part) for part in parts])
            except InvalidOperation as error:
                raise ValueError("Enter comma-separated decimal significance levels") from error
            return list(parts)

        values["significance_levels"] = fields.converted(
            "Significance levels (comma separated)", ", ".join(map(str, levels)), parse_levels
        )
        values["min_power"] = fields.converted("Minimum power for the fit", str(values["min_power"]), float)
