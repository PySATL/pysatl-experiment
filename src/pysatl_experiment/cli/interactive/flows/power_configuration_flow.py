"""Interactive configuration for power experiments."""

from decimal import Decimal

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.cli.interactive.flows.abstract_scenario_configuration_flow import (
    AbstractScenarioConfigurationFlow,
)
from pysatl_experiment.cli.interactive.flows.significance_execution_editor import SignificanceExecutionEditor
from pysatl_experiment.cli.interactive.scenario_editor import ScenarioEditor
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft
from pysatl_experiment.types.configuration.power_execution_config import PowerExecutionConfig


class PowerConfigurationFlow(AbstractScenarioConfigurationFlow):
    """Supply dialogs specific to power calculations."""

    @override
    def execution(self, draft: ConfigurationDraft, fields: WizardFields) -> None:
        """Collect exact significance levels and optional processing limits."""
        defaults = PowerExecutionConfig(significance_levels=[Decimal("0.05")]).model_dump(mode="json")
        values = {**defaults, **draft.mapping("execute")}
        draft.values["execute"] = SignificanceExecutionEditor().edit(values, fields)

    @override
    def hypothesis(self, scenario: dict[str, JsonValue], editor: ScenarioEditor) -> str:
        """Collect a full null distribution independently of the alternative."""
        editor.fields.ui.show(
            "Power: sample distribution is the alternative; hypothesis describes the null calibration."
        )
        null = editor.distribution(
            "Null hypothesis distribution", editor.fields.mapping(scenario.get("hypothesis", {}))
        )
        scenario["hypothesis"] = null
        return str(null["distribution_type"])
