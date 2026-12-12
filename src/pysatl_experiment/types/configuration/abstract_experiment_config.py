"""Common experiment metadata, independent of experiment-specific structure."""

from abc import ABC, abstractmethod
from typing import Annotated

from pydantic import Field

from pysatl_experiment.types.configuration.config_model import ConfigModel


class AbstractExperimentConfig(ConfigModel, ABC):
    """Represent validated metadata without imposing a particular pipeline."""

    experiment_name: Annotated[str, Field(strict=True, min_length=1, pattern=r"^\S+$")]
    experiment_type: Annotated[str, Field(strict=True, min_length=1)]

    @property
    @abstractmethod
    def kind(self) -> str:
        """Return the experiment family for component selection."""
