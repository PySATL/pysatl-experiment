"""Shared significance-level and batch dialogs for statistical calculations."""

from decimal import Decimal, InvalidOperation

from pydantic import JsonValue

from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.types.configuration.critical_value_execution_config import CriticalValueExecutionConfig


class SignificanceExecutionEditor:
    """Keep decimal input exact and reuse the configuration validation rules."""

    def edit(self, values: dict[str, JsonValue], fields: WizardFields) -> dict[str, JsonValue]:
        """Edit significance levels and positive processing limits."""

        def levels(text: str) -> list[JsonValue]:
            try:
                parsed = [Decimal(part.strip()) for part in text.split(",")]
            except InvalidOperation as error:
                raise ValueError("Enter decimal significance levels separated by commas") from error
            CriticalValueExecutionConfig(significance_levels=parsed)
            return [str(value) for value in parsed]

        current = values.get("significance_levels", ["0.05"])
        if not isinstance(current, list):
            raise ValueError("Significance levels must be a list")
        values["significance_levels"] = fields.converted(
            "Significance levels (comma separated)", ", ".join(map(str, current)), levels
        )
        if (
            fields.ui.select(
                "Processing options", {"done": "Use current defaults", "advanced": "Edit processing limits"}
            )
            == "advanced"
        ):
            for key in values:
                if key != "significance_levels":
                    values[key] = fields.integer(key.replace("_", " ").capitalize(), int(str(values[key])))
        return values
