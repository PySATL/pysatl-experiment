"""Explicit associations between source distributions and measured criteria."""

import json

from pydantic import Field, field_validator

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig


class ScenarioConfig(ConfigModel):
    """Group criteria that must receive the same source samples."""

    name: NonEmptyString
    hypothesis: NonEmptyString | None = None
    distribution: DistributionConfig
    criteria: list[CriterionConfig] = Field(min_length=1)

    @field_validator("criteria")
    @classmethod
    def unique_criteria(cls, values: list[CriterionConfig]) -> list[CriterionConfig]:
        """Reject duplicate criterion configurations while allowing parameter variants."""
        keys = [(item.criterion_code, json.dumps(item.parameters, sort_keys=True)) for item in values]
        if len(keys) != len(set(keys)):
            raise ValueError("Criterion configurations must be unique within a scenario")
        return values
