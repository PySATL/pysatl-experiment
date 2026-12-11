"""Efficiency calculation strategies."""

from abc import ABC, abstractmethod

from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_measures import (
    EfficiencyData,
    IEfficiencyMeasure,
)


class IEfficiencyCalculator(ABC):
    """Interface for an efficiency computation strategy."""

    @property
    @abstractmethod
    def code(self) -> str:
        """Return the short method code."""

    @abstractmethod
    def compute(self, measure: IEfficiencyMeasure, data: EfficiencyData) -> tuple[float, float | None]:
        """Return the coefficient and its standard error (None for analytic)."""


class NumericCalculator(IEfficiencyCalculator):
    """Compute the coefficient from experimental data."""

    @property
    def code(self) -> str:
        """Return the method code."""
        return "numeric"

    def compute(self, measure: IEfficiencyMeasure, data: EfficiencyData) -> tuple[float, float | None]:
        """Return the coefficient and its standard error."""
        return measure.numeric(data)


class AnalyticCalculator(IEfficiencyCalculator):
    """Compute the coefficient from an analytic formula."""

    @property
    def code(self) -> str:
        """Return the method code."""
        return "analytic"

    def compute(self, measure: IEfficiencyMeasure, data: EfficiencyData) -> tuple[float, float | None]:
        """Return the coefficient and None as the standard error.

        Raises
        ------
        ValueError
            If the measure has no analytic formula.
        """
        rho = measure.analytic(data)
        if rho is None:
            raise ValueError(
                f"No analytic formula available for measure {measure.code!r}. "
                f"Use method='numeric' or implement the formula."
            )
        return rho, None
