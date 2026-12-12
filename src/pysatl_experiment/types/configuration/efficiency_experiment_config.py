"""Validated configuration for estimating efficiency from saved power."""

from decimal import Decimal
from typing import Literal

from pydantic import Field, field_validator, model_validator
from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.power_execution_config import PowerExecutionConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig


class EfficiencyExperimentConfig(AbstractExperimentConfig):
    """Select a source scenario in the same database and an estimation strategy."""

    experiment_type: Literal["efficiency"] = "efficiency"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"] = "reuse"
    power_experiment: NonEmptyString
    scenario: NonEmptyString
    significance_levels: list[Decimal] = Field(min_length=1)
    measure: NonEmptyString = "hl"
    method: NonEmptyString = "numeric"
    min_power: float = Field(default=0.4, ge=0, lt=1)
    reports: list[ReportConfig] = Field(default_factory=list)

    @property
    @override
    def kind(self) -> str:
        """Return the registered experiment kind."""
        return self.experiment_type

    @field_validator("significance_levels")
    @classmethod
    def valid_levels(cls, values: list[Decimal]) -> list[Decimal]:
        """Apply the shared power precision and uniqueness rules."""
        return PowerExecutionConfig.valid_levels(values)

    @model_validator(mode="after")
    def distinct_experiments(self) -> "EfficiencyExperimentConfig":
        """Keep the experiment's identity separate from its source."""
        if self.experiment_name == self.power_experiment:
            raise ValueError("Efficiency and source power experiments must have different names")
        return self
