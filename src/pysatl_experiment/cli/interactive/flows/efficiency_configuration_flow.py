"""Interactive configuration for efficiency from persisted power results."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow
from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.cli.interactive.scenario_editor import ScenarioEditor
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
        return {"general": "General", "source": "Measure, inputs and fit", "reports": "Reports"}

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
            current = str(draft.values.get("measure", "hl"))
            measure = ui.select("Measure", {"hl": "Hodges-Lehmann", "bahadur": "Bahadur"}, current)
            if measure != current:
                for key in (
                    "scenario",
                    "power_experiment",
                    "min_power",
                    "significance_levels",
                    "seed",
                    "sample_sizes",
                    "samples_count",
                ):
                    draft.values.pop(key, None)
                draft.values.update(measure=measure, method="numeric")
            if measure == "bahadur":
                self._edit_bahadur(draft, fields, ScenarioEditor(fields, catalog))
            else:
                self._edit_source(draft, fields)
        else:
            raise ValueError(f"Unknown efficiency section {section!r}")

    @staticmethod
    def _edit_source(draft: ConfigurationDraft, fields: WizardFields) -> None:
        values = draft.values
        values["power_experiment"] = fields.text(
            "Source power experiment", str(values.get("power_experiment", "power"))
        )
        values["scenario"] = fields.text("Source scenario", str(values.get("scenario", "scenario_1")))
        levels = values.get("significance_levels", ["0.05"])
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
        values["min_power"] = fields.converted("Minimum power for the fit", str(values.get("min_power", 0.4)), float)

    @staticmethod
    def _edit_bahadur(draft: ConfigurationDraft, fields: WizardFields, editor: ScenarioEditor) -> None:
        values = draft.values
        scenario = fields.mapping(values.get("scenario", {}))
        scenario["name"] = fields.text("Scenario name", str(scenario.get("name", "scenario_1")))
        null = editor.distribution("Null distribution", fields.mapping(scenario.get("hypothesis", {})))
        scenario["hypothesis"] = null
        scenario["distribution"] = editor.distribution(
            "Alternative distribution", fields.mapping(scenario.get("distribution", {}))
        )
        fields.ui.show("For fixed parameters add the criterion argument parameters as a JSON object.")
        scenario["criteria"] = editor.criteria(scenario.get("criteria", []), str(null["distribution_type"]))
        values["scenario"] = scenario
        values["sample_sizes"] = fields.json_value(
            "Sample sizes (JSON array)", values.get("sample_sizes", list(range(1000, 10001, 1000)))
        )
        values["samples_count"] = fields.integer("Null trials per size", int(str(values.get("samples_count", 10000))))
        values["seed"] = fields.integer("Seed", int(str(values.get("seed", 42))), minimum=0)
