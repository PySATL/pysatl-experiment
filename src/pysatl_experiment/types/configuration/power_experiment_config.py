"""Validated configuration for empirical rejection probabilities."""

from typing import Literal

from pydantic import Field, field_validator, model_validator
from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.generation_config import GenerationConfig
from pysatl_experiment.types.configuration.power_execution_config import PowerExecutionConfig
from pysatl_experiment.types.configuration.power_scenario_config import PowerScenarioConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig


class PowerExperimentConfig(AbstractExperimentConfig):
    """Estimate power under explicit alternatives using a frozen null calibration."""

    experiment_type: Literal["power"] = "power"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"]
    generate: GenerationConfig
    scenarios: list[PowerScenarioConfig] = Field(min_length=1)
    execute: PowerExecutionConfig
    reports: list[ReportConfig] = Field(default_factory=list)

    @property
    @override
    def kind(self) -> str:
        """Return the open registry identifier."""
        return self.experiment_type

    @field_validator("scenarios")
    @classmethod
    def unique_names(cls, values: list[PowerScenarioConfig]) -> list[PowerScenarioConfig]:
        """Require unambiguous scenario labels."""
        if len({item.name for item in values}) != len(values):
            raise ValueError("Scenario names must be unique")
        return values

    @model_validator(mode="after")
    def valid_calibration_limits(self) -> "PowerExperimentConfig":
        """Reject impossible quality and memory requirements before opening storage."""
        if self.execute.calibration_min_samples > self.execute.catalog_max_statistics:
            raise ValueError("calibration_min_samples exceeds catalog_max_statistics")
        return self
