"""Efficiency experiment configuration model."""

from dataclasses import dataclass

from pysatl_experiment.configuration.experiment_config.experiment_config import ExperimentConfig
from pysatl_experiment.configuration.models.alternative import Alternative


@dataclass
class EfficiencyExperimentConfig(ExperimentConfig):
    """
    Statistical efficiency experiment configuration.

    Attributes
    ----------
    alternatives : list[Alternative]
        Alternative distributions used for efficiency estimation.
    significance_levels : list[float]
        Significance levels.
    measure : str
        Measure of efficiency to compute.
    method : str
        Method for efficiency estimation.
    """

    alternatives: list[Alternative]
    significance_levels: list[float]
    measure: str
    method: str
