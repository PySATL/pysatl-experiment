"""Efficiency measure and calculation registries."""

from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_calculators import (
    AnalyticCalculator,
    IEfficiencyCalculator,
    NumericCalculator,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_measures import (
    HodgesLehmannMeasure,
    IEfficiencyMeasure,
)


MEASURES: dict[str, IEfficiencyMeasure] = {
    "hl": HodgesLehmannMeasure(),
    # "bahadur": BahadurMeasure(),
}

CALCULATORS: dict[str, IEfficiencyCalculator] = {
    "numeric": NumericCalculator(),
    "analytic": AnalyticCalculator(),
}
