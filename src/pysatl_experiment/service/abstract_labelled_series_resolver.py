"""Shared series resolution for labelled generation and retrieval."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.generation.resolved_labelled_series import ResolvedLabelledSeries


class AbstractLabelledSeriesResolver(ABC):
    """Determine the same series for planning and reading without accessing storage."""

    @abstractmethod
    def resolve(self, config: GenerationOnlyExperimentConfig) -> ResolvedLabelledSeries:
        """Resolve the generator and validate the bounds before returning the series."""
