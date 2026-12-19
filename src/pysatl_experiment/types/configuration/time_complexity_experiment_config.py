"""Validated configuration for the time complexity experiment."""

from typing import Literal

from pydantic import Field, field_validator
from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.generation_config import GenerationConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.configuration.scenario_config import ScenarioConfig
from pysatl_experiment.types.configuration.time_complexity_execution_config import TimeComplexityExecutionConfig


class TimeComplexityExperimentConfig(AbstractExperimentConfig):
    """Combine generation, explicit scenarios, timing settings, and reports."""

    experiment_type: Literal["time_complexity"] = "time_complexity"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"]
    generate: GenerationConfig
    scenarios: list[ScenarioConfig] = Field(min_length=1)
    execute: TimeComplexityExecutionConfig
    reports: list[ReportConfig] = Field(default_factory=list)

    @property
    @override
    def kind(self) -> str:
        """Return the supported experiment family."""
        return self.experiment_type

    @field_validator("scenarios")
    @classmethod
    def unique_scenarios(cls, values: list[ScenarioConfig]) -> list[ScenarioConfig]:
        """Reject ambiguous scenario names."""
        names = [item.name for item in values]
        if len(names) != len(set(names)):
            raise ValueError("Scenario names must be unique")
        return values
