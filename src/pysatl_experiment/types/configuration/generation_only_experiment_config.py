"""Validated configuration for the generation-only experiment."""

from typing import Literal

from typing_extensions import override

from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.constraints import NonEmptyString
from pysatl_experiment.types.configuration.generation_config import GenerationConfig
from pysatl_experiment.types.configuration.labelled_distribution_config import LabelledDistributionConfig


class GenerationOnlyExperimentConfig(AbstractExperimentConfig):
    """Configure labelled generation without criteria or reports."""

    experiment_type: Literal["generation_only"] = "generation_only"
    storage_connection: NonEmptyString
    run_mode: Literal["reuse", "overwrite"]
    generate: GenerationConfig
    distribution: LabelledDistributionConfig

    @property
    @override
    def kind(self) -> str:
        """Return the supported experiment family."""
        return self.experiment_type
