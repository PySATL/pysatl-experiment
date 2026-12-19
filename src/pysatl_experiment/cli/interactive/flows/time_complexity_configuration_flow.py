"""Interactive configuration for timing experiments."""

from typing_extensions import override

from pysatl_experiment.cli.interactive.flows.abstract_scenario_configuration_flow import (
    AbstractScenarioConfigurationFlow,
)
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig


class TimeComplexityConfigurationFlow(AbstractScenarioConfigurationFlow):
    """Keep measurement isolation distinct from generation parallelism."""

    @override
    def execution(self, draft: ConfigurationDraft, fields: WizardFields) -> None:
        """Collect timing mode, repetition counts, and advanced measurement settings."""
        values = draft.mapping("execute")
        measurement = {
            **MeasurementConfig(mode="single_call").model_dump(mode="json"),
            **fields.mapping(values.get("measurement", {})),
        }
        measurement["mode"] = fields.ui.select(
            "Measurement mode",
            {"single_call": "Time individual calls", "calibrated_loop": "Time calibrated blocks of calls"},
            str(measurement["mode"]),
        )
        measurement["warmup_calls"] = fields.integer("Warmup calls", int(str(measurement["warmup_calls"])), minimum=0)
        measurement["repeats_per_sample"] = fields.integer(
            "Repeats per sample", int(str(measurement["repeats_per_sample"]))
        )
        if measurement["mode"] == "calibrated_loop":
            measurement["target_block_duration_ms"] = fields.integer(
                "Target block duration (ms)", int(str(measurement.get("target_block_duration_ms") or 10))
            )
        else:
            measurement["target_block_duration_ms"] = None
        fields.ui.show("Measurements run sequentially; generation workers are configured separately.")
        if (
            fields.ui.select("Timing options", {"done": "Use current defaults", "advanced": "Edit advanced settings"})
            == "advanced"
        ):
            for key in (
                "process_runs",
                "library_threads",
                "order_seed",
                "order_window_size",
                "calibration_max_calls",
                "calibration_max_attempts",
            ):
                measurement[key] = fields.integer(
                    key.replace("_", " ").capitalize(),
                    int(str(measurement[key])),
                    minimum=0 if key == "order_seed" else 1,
                )
            for key, default in (("read_batch_size", 10), ("write_batch_size", 100)):
                values[key] = fields.integer(key.replace("_", " ").capitalize(), int(str(values.get(key, default))))
        values["measurement"] = measurement
        draft.values["execute"] = values
