"""Explicit null and alternative distributions for power estimation."""

from pydantic import Field, field_validator

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.scenario_config import ScenarioConfig


class PowerScenarioConfig(ConfigModel):
    """Generate from distribution while testing the separately specified hypothesis."""

    name: NonEmptyString
    hypothesis: DistributionConfig
    distribution: DistributionConfig
    criteria: list[CriterionConfig] = Field(min_length=1)

    @field_validator("criteria")
    @classmethod
    def unique_criteria(cls, values: list[CriterionConfig]) -> list[CriterionConfig]:
        """Reject identical criterion configurations within one scenario."""
        return ScenarioConfig.unique_criteria(values)
