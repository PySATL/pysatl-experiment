"""Descriptions of source distributions."""

from pydantic import Field

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import FiniteNumber, NonEmptyString


class DistributionConfig(ConfigModel):
    """Identify a generator and its named numeric parameters."""

    distribution_type: NonEmptyString
    distribution_params: dict[str, FiniteNumber] = Field(default_factory=dict)
