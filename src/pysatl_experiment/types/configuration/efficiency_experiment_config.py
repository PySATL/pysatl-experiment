"""Validated configuration for efficiency from saved power or Monte Carlo tail counts."""

from decimal import Decimal
from typing import Literal

from pydantic import Field, SerializerFunctionWrapHandler, field_validator, model_serializer, model_validator
from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString, NonNegativeInt, PositiveInt
from pysatl_experiment.types.configuration.generation_config import GenerationConfig
from pysatl_experiment.types.configuration.power_execution_config import PowerExecutionConfig
from pysatl_experiment.types.configuration.power_scenario_config import PowerScenarioConfig
from pysatl_experiment.types.configuration.report_config import ReportConfig


class EfficiencyExperimentConfig(AbstractExperimentConfig):
    """Use a named power scenario or an explicit Bahadur scenario."""

    experiment_type: Literal["efficiency"] = "efficiency"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"] = "reuse"
    power_experiment: NonEmptyString | None = None
    scenario: NonEmptyString | PowerScenarioConfig
    significance_levels: list[Decimal] | None = Field(default=None, min_length=1)
    measure: NonEmptyString = "hl"
    method: NonEmptyString = "numeric"
    min_power: float = Field(default=0.4, ge=0, lt=1)
    sample_sizes: list[PositiveInt] = Field(default_factory=lambda: list(range(1000, 10001, 1000)), min_length=5)
    samples_count: PositiveInt = 10000
    seed: NonNegativeInt = 42
    reports: list[ReportConfig] = Field(default_factory=list)

    @property
    @override
    def kind(self) -> str:
        """Return the registered experiment kind."""
        return self.experiment_type

    @field_validator("significance_levels")
    @classmethod
    def valid_levels(cls, values: list[Decimal] | None) -> list[Decimal] | None:
        """Apply the shared power precision and uniqueness rules."""
        return None if values is None else PowerExecutionConfig.valid_levels(values)

    @field_validator("sample_sizes")
    @classmethod
    def ordered_sizes(cls, values: list[int]) -> list[int]:
        """Use the generation rules and fit in order of increasing sample size."""
        return sorted(GenerationConfig.unique_sizes(values))

    def _unused_fields(self) -> set[str]:
        if self.measure == "bahadur":
            return {"power_experiment", "significance_levels", "min_power"}
        return {"sample_sizes", "samples_count", "seed"}

    @model_validator(mode="after")
    def validate_source(self) -> "EfficiencyExperimentConfig":
        """Require one compatible source and keep its identity separate."""
        if unused := self.model_fields_set & self._unused_fields():
            raise ValueError(f"Unexpected fields for {self.measure}: {', '.join(sorted(unused))}")
        if self.measure == "bahadur":
            if not isinstance(self.scenario, PowerScenarioConfig):
                raise ValueError("Bahadur requires a scenario with hypothesis, distribution and criteria")
            return self
        if not isinstance(self.scenario, str) or self.power_experiment is None or self.significance_levels is None:
            raise ValueError("A power_experiment, scenario name and significance_levels are required")
        if self.experiment_name == self.power_experiment:
            raise ValueError("Efficiency and source power experiments must have different names")
        return self

    @model_serializer(mode="wrap")
    def snapshot(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Keep stored configurations valid for the selected measure on reload."""
        data: dict[str, object] = handler(self)
        for key in self._unused_fields():
            data.pop(key, None)
        return data
