"""Tests for the efficiency registries."""

from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_calculators import (
    IEfficiencyCalculator,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_measures import IEfficiencyMeasure
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_registry import (
    CALCULATORS,
    MEASURES,
)


# Checks that the Hodges-Lehmann measure is registered.
def test_measures_contain_hl() -> None:
    assert "hl" in MEASURES
    assert isinstance(MEASURES["hl"], IEfficiencyMeasure)


# Checks that both computation methods are registered.
def test_calculators_contain_methods() -> None:
    assert set(CALCULATORS) >= {"numeric", "analytic"}
    assert all(isinstance(c, IEfficiencyCalculator) for c in CALCULATORS.values())
