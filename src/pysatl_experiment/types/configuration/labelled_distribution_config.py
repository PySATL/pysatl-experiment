"""Distribution arguments for labelled generation."""

from pydantic import Field

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import FiniteNumber, NonEmptyString
from pysatl_experiment.types.configuration.uniform_parameter_config import UniformParameterConfig


class LabelledDistributionConfig(ConfigModel):
    """Accept numeric constants and per-sample uniform draws."""

    distribution_type: NonEmptyString
    distribution_params: dict[NonEmptyString, FiniteNumber | UniformParameterConfig] = Field(default_factory=dict)
