"""Interactive configuration for critical_value experiments."""

from decimal import Decimal

from typing_extensions import override

from pysatl_experiment.cli.interactive.flows.abstract_scenario_configuration_flow import (
    AbstractScenarioConfigurationFlow,
)
from pysatl_experiment.cli.interactive.flows.significance_execution_editor import SignificanceExecutionEditor
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft
from pysatl_experiment.types.configuration.critical_value_execution_config import CriticalValueExecutionConfig


class CriticalValueConfigurationFlow(AbstractScenarioConfigurationFlow):
    """Supply dialogs specific to critical_value calculations."""

    @override
    def execution(self, draft: ConfigurationDraft, fields: WizardFields) -> None:
        """Collect exact significance levels and optional processing limits."""
        defaults = CriticalValueExecutionConfig(significance_levels=[Decimal("0.05")]).model_dump(mode="json")
        values = {**defaults, **draft.mapping("execute")}
        draft.values["execute"] = SignificanceExecutionEditor().edit(values, fields)
