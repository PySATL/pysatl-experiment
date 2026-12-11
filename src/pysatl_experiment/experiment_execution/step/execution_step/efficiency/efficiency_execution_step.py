"""Efficiency experiment execution step."""

from dataclasses import dataclass

from pysatl_experiment.configuration.generator_registry import to_code
from pysatl_experiment.configuration.models.alternative import Alternative
from pysatl_experiment.configuration.models.parameters import NumericParameters
from pysatl_experiment.experiment_execution.step.abstract_experiment_step import IExperimentStep
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_calculators import (
    IEfficiencyCalculator,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_measures import (
    EfficiencyData,
    IEfficiencyMeasure,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_worker import (
    EfficiencyWorker,
    EfficiencyWorkerResult,
)
from pysatl_experiment.experiment_execution.step.execution_step.execution_step_data import (
    HypothesisGeneratorData,
)
from pysatl_experiment.persistence.models.efficiency import EfficiencyModel, IEfficiencyStorage
from pysatl_experiment.persistence.models.power import IPowerStorage, PowerQuery


@dataclass
class EfficiencyStepData:
    """
    Data for a single efficiency evaluation.

    Attributes
    ----------
    criterion_code : str
        Statistical criterion code.
    criterion_parameters : NumericParameters
        Parameters of the criterion.
    alternative : Alternative
        Alternative distribution descriptor.
    significance_level : float
        Significance level (alpha).
    """

    criterion_code: str
    criterion_parameters: NumericParameters
    alternative: Alternative
    significance_level: float


class EfficiencyExecutionStep(IExperimentStep):
    """
    Execution step that evaluates statistical efficiency.

    Parameters
    ----------
    experiment_id : int
        Experiment identifier.
    hypothesis_generator_data : HypothesisGeneratorData
        Null hypothesis generator descriptor.
    step_config : list[EfficiencyStepData]
        Combinations to evaluate.
    sample_sizes : list[int]
        Sample sizes to read from the power storage.
    monte_carlo_count : int
        Monte Carlo count used by the power experiment.
    power_storage : IPowerStorage
        Storage with power results.
    result_storage : IEfficiencyStorage
        Storage for efficiency results.
    measure : IEfficiencyMeasure
        Efficiency measure.
    calculator : IEfficiencyCalculator
        Computation strategy.
    """

    def __init__(
        self,
        experiment_id: int,
        hypothesis_generator_data: HypothesisGeneratorData,
        step_config: list[EfficiencyStepData],
        sample_sizes: list[int],
        monte_carlo_count: int,
        power_storage: IPowerStorage,
        result_storage: IEfficiencyStorage,
        measure: IEfficiencyMeasure,
        calculator: IEfficiencyCalculator,
    ) -> None:
        self.experiment_id = experiment_id
        self.hypothesis_generator_data = hypothesis_generator_data
        self.step_config = step_config
        self.sample_sizes = sample_sizes
        self.monte_carlo_count = monte_carlo_count
        self.power_storage = power_storage
        self.result_storage = result_storage
        self.measure = measure
        self.calculator = calculator

    def run(self) -> None:
        """Execute the efficiency evaluation."""
        models: list[EfficiencyModel] = []
        for step_data in self.step_config:
            data = self._build_data(step_data)
            worker = EfficiencyWorker(data, self.measure, self.calculator)
            models.append(self._to_model(worker.execute()))
        if models:
            self.result_storage.bulk_insert_data(models)

    def _build_data(self, step_data: EfficiencyStepData) -> EfficiencyData:
        """
        Read power results and build the evaluation context.

        Parameters
        ----------
        step_data : EfficiencyStepData
            Combination to evaluate.

        Returns
        -------
        EfficiencyData
            Context with the power series.
        """
        sizes: list[int] = []
        powers: list[float] = []
        for sample_size in self.sample_sizes:
            query = PowerQuery(
                criterion_code=step_data.criterion_code,
                criterion_parameters=step_data.criterion_parameters,
                sample_size=sample_size,
                alternative_code=to_code(step_data.alternative.distribution_type),
                alternative_parameters=step_data.alternative.parameters,
                monte_carlo_count=self.monte_carlo_count,
                significance_level=step_data.significance_level,
            )
            model = self.power_storage.get_data(query)
            if model is None:
                continue
            sizes.append(sample_size)
            powers.append(sum(model.results_criteria) / len(model.results_criteria))

        return EfficiencyData(
            criterion_code=step_data.criterion_code,
            significance_level=step_data.significance_level,
            n=sizes,
            power=powers,
            p_values=None,
            monte_carlo_count=self.monte_carlo_count,
            hypothesis_generator_data=self.hypothesis_generator_data,
            alternative=step_data.alternative,
        )

    def _to_model(self, result: EfficiencyWorkerResult) -> EfficiencyModel:
        """
        Convert a worker result into a storage model.

        Parameters
        ----------
        result : EfficiencyWorkerResult
            Worker result.

        Returns
        -------
        EfficiencyModel
            Storage model.
        """
        ci = result.ci or (None, None)
        return EfficiencyModel(
            experiment_id=self.experiment_id,
            criterion_code=result.criterion_code,
            alternative_code=result.alternative_code,
            significance_level=result.significance_level,
            measure=result.measure,
            method=result.method,
            rho=result.rho,
            std_error=result.std_error,
            ci_low=ci[0],
            ci_high=ci[1],
        )
