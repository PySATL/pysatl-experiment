"""Reusable section composition for scenario-based built-in experiments."""

from abc import abstractmethod
from collections.abc import Mapping

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow
from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.cli.interactive.scenario_editor import ScenarioEditor
from pysatl_experiment.cli.interactive.shared_configuration_sections import SharedConfigurationSections
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class AbstractScenarioConfigurationFlow(AbstractConfigurationFlow):
    """Compose common dialogs while keeping execution and null semantics replaceable."""

    @property
    @override
    def sections(self) -> Mapping[str, str]:
        """Describe the sections used by the built-in scenario experiments."""
        return {
            "general": "Identity and storage",
            "generation": "Sample generation",
            "scenarios": "Scenarios",
            "execution": "Calculation settings",
            "reports": "Reports",
        }

    @override
    def edit(
        self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
    ) -> None:
        fields = WizardFields(ui)
        shared = SharedConfigurationSections(fields, catalog)
        actions = {"general": shared.general, "generation": shared.generation, "reports": shared.reports}
        if section == "scenarios":
            ScenarioEditor(fields, catalog).edit(draft, self.hypothesis)
        elif section == "execution":
            self.execution(draft, fields)
        else:
            actions[section](draft)

    def hypothesis(self, scenario: dict[str, JsonValue], editor: ScenarioEditor) -> str:
        """Default the tested family to the sample distribution when unspecified."""
        fields = editor.fields
        source = fields.mapping(scenario["distribution"])
        mode = fields.ui.select(
            "Tested hypothesis",
            {"same": "Same family as sample distribution", "other": "Another family"},
            "other" if scenario.get("hypothesis") else "same",
        )
        if mode == "same":
            scenario.pop("hypothesis", None)
            return str(source["distribution_type"])
        family = fields.component("Hypothesis family", editor.catalog.generators(), str(scenario.get("hypothesis", "")))
        scenario["hypothesis"] = family
        return family

    @abstractmethod
    def execution(self, draft: ConfigurationDraft, fields: WizardFields) -> None:
        """Edit the calculation settings of one experiment kind."""
