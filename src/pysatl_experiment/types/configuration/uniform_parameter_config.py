"""Uniform sampling policy for one generator argument."""

import math
from typing import Literal

from pydantic import model_validator

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import FiniteNumber


class UniformParameterConfig(ConfigModel):
    """Draw a fresh value from a half-open interval for each sample."""

    type: Literal["random_uniform"]
    low: FiniteNumber
    high: FiniteNumber

    @model_validator(mode="after")
    def validate_interval(self) -> "UniformParameterConfig":
        """Require an ordered interval with representable width."""
        if self.low >= self.high or not math.isfinite(self.high - self.low):
            raise ValueError("Expected low < high with finite width")
        return self
