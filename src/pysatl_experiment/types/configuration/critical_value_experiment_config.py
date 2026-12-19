"""Validated empirical null-distribution experiment configuration."""

from typing import Literal

from pydantic import Field, field_validator, model_validator
from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.critical_value_execution_config import CriticalValueExecutionConfig
from pysatl_experiment.types.configuration.generation_config import GenerationConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.configuration.scenario_config import ScenarioConfig


class CriticalValueExperimentConfig(AbstractExperimentConfig):
    """Generate under the null and estimate empirical critical bounds."""

    experiment_type: Literal["critical_value"] = "critical_value"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"]
    generate: GenerationConfig
    scenarios: list[ScenarioConfig] = Field(min_length=1)
    execute: CriticalValueExecutionConfig
    reports: list[ReportConfig] = Field(default_factory=list)

    @property
    @override
    def kind(self) -> str:
        """Return the registry identifier for critical-value experiments."""
        return self.experiment_type

    @field_validator("scenarios")
    @classmethod
    def validate_scenarios(cls, values: list[ScenarioConfig]) -> list[ScenarioConfig]:
        """Require unique labels and generation within the tested null family."""
        if len({scenario.name for scenario in values}) != len(values):
            raise ValueError("Scenario names must be unique")
        for scenario in values:
            if scenario.hypothesis is not None and scenario.hypothesis != scenario.distribution.distribution_type:
                raise ValueError("Critical-value samples must come from the null hypothesis family")
        return values

    @model_validator(mode="after")
    def bounded_publication(self) -> "CriticalValueExperimentConfig":
        """Reject oversized whole-array publication before opening any database."""
        if self.generate.samples_count > self.execute.catalog_max_statistics:
            raise ValueError("Library publication exceeds catalog_max_statistics; increase catalog_max_statistics")
        return self
