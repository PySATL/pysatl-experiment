"""Efficiency evaluation worker."""

from dataclasses import dataclass

from pysatl_experiment.configuration.generator_registry import to_code
from pysatl_experiment.experiment_execution.step.execution_step.abstract_worker import IWorker, WorkerResult
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_calculators import (
    IEfficiencyCalculator,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_measures import (
    EfficiencyData,
    IEfficiencyMeasure,
)


@dataclass
class EfficiencyWorkerResult(WorkerResult):
    """
    Result of a single efficiency evaluation.

    Attributes
    ----------
    criterion_code : str
        Statistical criterion code.
    alternative_code : str
        Alternative distribution code.
    significance_level : float
        Significance level (alpha).
    measure : str
        Efficiency measure code.
    method : str
        Computation method.
    rho : float
        Estimated efficiency coefficient.
    std_error : float | None
        Standard error of the estimate.
    ci : tuple[float, float] | None
        Confidence interval for the coefficient.
    """

    criterion_code: str
    alternative_code: str
    significance_level: float
    measure: str
    method: str
    rho: float
    std_error: float | None = None
    ci: tuple[float, float] | None = None


class EfficiencyWorker(IWorker[EfficiencyWorkerResult]):
    """
    Worker that evaluates one efficiency combination.

    Parameters
    ----------
    data : EfficiencyData
        Experimental data for one combination.
    measure : IEfficiencyMeasure
        Efficiency measure.
    calculator : IEfficiencyCalculator
        Computation strategy.
    """

    def __init__(
        self,
        data: EfficiencyData,
        measure: IEfficiencyMeasure,
        calculator: IEfficiencyCalculator,
    ) -> None:
        self.data = data
        self.measure = measure
        self.calculator = calculator

    def execute(self) -> EfficiencyWorkerResult:
        """
        Execute efficiency evaluation.

        Returns
        -------
        EfficiencyWorkerResult
            Computed efficiency coefficient with uncertainty.
        """
        rho, std_error = self.calculator.compute(self.measure, self.data)
        ci = (rho - 1.96 * std_error, rho + 1.96 * std_error) if std_error is not None else None
        return EfficiencyWorkerResult(
            criterion_code=self.data.criterion_code,
            alternative_code=to_code(self.data.alternative.distribution_type),
            significance_level=self.data.significance_level,
            measure=self.measure.code,
            method=self.calculator.code,
            rho=rho,
            std_error=std_error,
            ci=ci,
        )
