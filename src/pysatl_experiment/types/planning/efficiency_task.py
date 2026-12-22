"""Work assigned to the efficiency calculation step."""

from dataclasses import dataclass

from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


@dataclass(frozen=True)
class EfficiencyTask(ExperimentTask):
    """Estimate one curve from known source selectors."""

    experiment_name: str
    curve: EfficiencyCurve
    strategy: tuple[str, str]
    min_power: float
    hypothesis: DistributionConfig
    distribution: DistributionConfig

    @property
    def result_id(self) -> str:
        """Expose the stored result key to the shared report step."""
        return self.curve.result_id
