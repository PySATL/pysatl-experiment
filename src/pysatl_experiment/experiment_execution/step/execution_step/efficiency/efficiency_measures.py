"""
Efficiency measures and the shared evaluation context.

This module defines the data container passed to every measure, the
measure interface and the built-in Hodges-Lehmann implementation.
"""

import math
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from pysatl_criterion import DistributionType

from pysatl_experiment.configuration.models.alternative import Alternative
from pysatl_experiment.configuration.models.parameters import NumericParameters
from pysatl_experiment.experiment_execution.step.execution_step.execution_step_data import (
    HypothesisGeneratorData,
)


def _named_parameters(parameters: NumericParameters) -> dict[str, float] | None:
    """
    Convert parameter container to a mapping for the normal distribution.

    Parameters
    ----------
    parameters : NumericParameters
        Either ``{"mean": ..., "var": ...}`` or a positional ``[mean, var]``.

    Returns
    -------
    dict[str, float] | None
        Named parameters, or None when the layout is not recognised.
    """
    if isinstance(parameters, dict):
        if "mean" in parameters and "var" in parameters:
            return {"mean": float(parameters["mean"]), "var": float(parameters["var"])}
        return None

    if isinstance(parameters, (list, tuple)) and len(parameters) == 2:
        return {"mean": float(parameters[0]), "var": float(parameters[1])}

    return None


@dataclass(frozen=True)
class EfficiencyData:
    """
    Context for a single (criterion, alternative, significance level) evaluation.

    Attributes
    ----------
    criterion_code : str
        Statistical criterion code.
    significance_level : float
        Significance level (alpha).
    n : Sequence[int]
        Sample sizes available for the combination.
    power : Sequence[float]
        Empirical power for each sample size.
    p_values : Sequence[float] | None
        Mean p-values for each sample size, or None when not stored.
    monte_carlo_count : int
        Number of Monte Carlo simulations used to obtain power values.
    hypothesis_generator_data : HypothesisGeneratorData
        Null hypothesis generator descriptor.
    alternative : Alternative
        Alternative distribution descriptor.
    """

    criterion_code: str
    significance_level: float
    n: Sequence[int]
    power: Sequence[float]
    p_values: Sequence[float] | None
    monte_carlo_count: int
    hypothesis_generator_data: HypothesisGeneratorData
    alternative: Alternative


class IEfficiencyMeasure(ABC):
    """
    Interface for a statistical efficiency measure.

    A measure defines how the efficiency coefficient is derived: from
    experimental data (:meth:`numeric`) or from an analytic formula
    (:meth:`analytic`).
    """

    @property
    @abstractmethod
    def code(self) -> str:
        """
        Return the short measure code used in configuration.

        Returns
        -------
        str
            Measure code, such as ``"hl"`` or ``"bahadur"``.
        """

    @abstractmethod
    def numeric(self, data: EfficiencyData) -> tuple[float, float]:
        """
        Estimate the efficiency coefficient from experimental data.

        Parameters
        ----------
        data : EfficiencyData
            Experimental data for a single combination.

        Returns
        -------
        tuple[float, float]
            Estimated coefficient and its standard error.
        """

    @abstractmethod
    def analytic(self, data: EfficiencyData) -> float | None:
        """
        Compute the efficiency coefficient from an analytic formula.

        Parameters
        ----------
        data : EfficiencyData
            Experimental context used for distribution parameters.

        Returns
        -------
        float | None
            Coefficient value, or None when no formula is available.
        """


class HodgesLehmannMeasure(IEfficiencyMeasure):
    """
    Hodges-Lehmann efficiency measure.

    The exponent rho is estimated from the exponential tail of the
    type-II error rate: ``ln(1 - power) = ln C - rho * n``.

    Parameters
    ----------
    min_power : float
        Power threshold below which points are ignored (default 0.4).
    """

    def __init__(self, min_power: float = 0.4) -> None:
        self.min_power = min_power

    @property
    def code(self) -> str:
        """
        Return the measure code.

        Returns
        -------
        str
            Measure code.
        """
        return "hl"

    def numeric(self, data: EfficiencyData) -> tuple[float, float]:
        """
        Estimate the exponent from the power series.

        Parameters
        ----------
        data : EfficiencyData
            Experimental data.

        Returns
        -------
        tuple[float, float]
            Estimated exponent and its standard error.

        Raises
        ------
        ValueError
            If there are too few points in the exponential regime.
        """
        n = np.asarray(data.n, dtype=float)
        p = np.asarray(data.power, dtype=float)

        mask = (p > 0.0) & (p < 1.0) & (p >= self.min_power)
        nn, pp = n[mask], p[mask]
        if len(nn) < 3:
            raise ValueError(
                f"Not enough points to estimate Hodges-Lehmann efficiency for "
                f"{data.criterion_code!r}: need at least 3 points with power >= {self.min_power}."
            )

        y = np.log(1.0 - pp)
        w = data.monte_carlo_count * (1.0 - pp) / pp
        design = np.column_stack([np.ones(len(nn)), nn])
        weight = np.diag(w)

        beta = np.linalg.solve(design.T @ weight @ design, design.T @ weight @ y)

        residuals = y - design @ beta
        sigma2 = float(residuals.T @ weight @ residuals) / (len(nn) - 2)
        covariance = sigma2 * np.linalg.inv(design.T @ weight @ design)

        rho = float(-beta[1])
        std_error = float(np.sqrt(covariance[1, 1]))
        return rho, std_error

    def analytic(self, data: EfficiencyData) -> float | None:
        """
        Compute the asymptotic exponent (Kullback-Leibler rate).

        Parameters
        ----------
        data : EfficiencyData
            Experimental context with distribution parameters.

        Returns
        -------
        float | None
            Asymptotic exponent, or None when parameters are unsupported.

        Notes
        -----
        For consistent tests the asymptotic Hodges-Lehmann exponent equals
        ``KL(F1 || F0)``. This is a *limit* value; the numeric estimate is
        finite-sample and is not expected to match it.

        Only the normal location-scale family is supported.
        """
        if data.alternative.distribution_type != DistributionType.NORMAL:
            return None

        hypothesis = _named_parameters(data.hypothesis_generator_data.parameters)
        alternative = _named_parameters(data.alternative.parameters)
        if hypothesis is None or alternative is None:
            return None

        mean_0, var_0 = hypothesis["mean"], hypothesis["var"]
        mean_1, var_1 = alternative["mean"], alternative["var"]
        if var_0 <= 0 or var_1 <= 0:
            return None

        return math.log(math.sqrt(var_0 / var_1)) + (var_1 + (mean_1 - mean_0) ** 2) / (2.0 * var_0) - 0.5
