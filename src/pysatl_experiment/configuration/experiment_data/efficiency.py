"""Efficiency experiment data model."""

from dataclasses import dataclass

from pysatl_experiment.configuration.experiment_config import EfficiencyExperimentConfig
from pysatl_experiment.configuration.experiment_data.experiment_data import ExperimentData


@dataclass
class EfficiencyExperimentData(ExperimentData[EfficiencyExperimentConfig]):
    """Experiment data for statistical efficiency  estimation."""
