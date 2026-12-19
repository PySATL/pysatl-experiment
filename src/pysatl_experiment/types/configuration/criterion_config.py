"""Descriptions of criterion implementations."""

from pydantic import Field, JsonValue

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import NonEmptyString


class CriterionConfig(ConfigModel):
    """Identify a criterion and its constructor arguments."""

    criterion_code: NonEmptyString
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
