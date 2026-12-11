"""Efficiency experiment factory."""

from typing_extensions import override

from pysatl_criterion.persistence.models.base import IDataStorage
from pysatl_experiment.configuration.experiment_data.efficiency import EfficiencyExperimentData
from pysatl_experiment.configuration.generator_registry import to_code
from pysatl_experiment.experiment_execution.experiment_factory.abstract_experiment_factory import (
    AbstractExperimentFactory,
)
from pysatl_experiment.experiment_execution.step.abstract_experiment_step import IExperimentStep
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_execution_step import (
    EfficiencyExecutionStep,
    EfficiencyStepData,
)
from pysatl_experiment.experiment_execution.step.execution_step.efficiency.efficiency_registry import (
    CALCULATORS,
    MEASURES,
)
from pysatl_experiment.experiment_execution.step.report_step.efficiency.efficiency_report_step import (
    EfficiencyReportBuildingStep,
)
from pysatl_experiment.persistence.criterion_efficiency_storage import AlchemyEfficiencyStorage

from pysatl_experiment.experiment_execution.step.execution_step.execution_step_data import HypothesisGeneratorData
from pysatl_experiment.persistence.criterion_power_storage import AlchemyPowerStorage
from pysatl_experiment.persistence.models.efficiency import IEfficiencyStorage
from pysatl_experiment.persistence.models.experiment import IExperimentStorage
from pysatl_experiment.persistence.models.random_values import IRandomValuesStorage


class EfficiencyExperimentFactory(
    AbstractExperimentFactory[
        EfficiencyExperimentData,
        IExperimentStep,
        EfficiencyExecutionStep,
        EfficiencyReportBuildingStep,
        IEfficiencyStorage,
    ]
):
    """
    Factory that assembles the efficiency experiment pipeline.

    Parameters
    ----------
    experiment_data : EfficiencyExperimentData
        Efficiency experiment configuration and metadata.
    """

    def __init__(self, experiment_data: EfficiencyExperimentData):
        """
        Initialize the factory.

        Parameters
        ----------
        experiment_data : EfficiencyExperimentData
            Efficiency experiment configuration and execution metadata.
        """
        super().__init__(experiment_data)

    @override
    def _create_generation_step(self, random_values_storage: IRandomValuesStorage) -> IExperimentStep | None:
        """
        Create a generation step.

        The efficiency experiment reuses power results and does not
        generate samples.

        Returns
        -------
        IExperimentStep | None
            Always None.
        """
        return None

    @override
    def _create_execution_step(
        self,
        data_storage: IRandomValuesStorage,
        result_storage: IEfficiencyStorage,
        experiment_storage: IExperimentStorage,
    ) -> EfficiencyExecutionStep:
        """
        Create the efficiency execution step.

        Parameters
        ----------
        data_storage : IRandomValuesStorage
            Random values storage.
        result_storage : IEfficiencyStorage
            Efficiency result storage.
        experiment_storage : IExperimentStorage
            Experiment metadata storage.

        Returns
        -------
        EfficiencyExecutionStep
            Configured execution step.
        """
        config = self.experiment_data.config
        experiment_id = self._get_experiment_id(experiment_storage)
        hypothesis_code, hypothesis_parameters, _ = self._get_hypothesis_generator_metadata()
        hypothesis_generator_data = HypothesisGeneratorData(
            generator_name=hypothesis_code,
            parameters=hypothesis_parameters,
        )

        measure = MEASURES[config.measure]
        calculator = CALCULATORS[config.method]

        step_config: list[EfficiencyStepData] = []
        for criterion_config in self._get_criteria_config():
            for alternative in config.alternatives:
                for significance_level in config.significance_levels:
                    step_config.append(
                        EfficiencyStepData(
                            criterion_code=criterion_config.criterion_code,
                            criterion_parameters=criterion_config.criterion.parameters,
                            alternative=alternative,
                            significance_level=significance_level,
                        )
                    )

        return EfficiencyExecutionStep(
            experiment_id=experiment_id,
            hypothesis_generator_data=hypothesis_generator_data,
            step_config=step_config,
            sample_sizes=config.sample_sizes,
            monte_carlo_count=config.monte_carlo_count,
            power_storage=AlchemyPowerStorage(config.storage_connection),
            result_storage=result_storage,
            measure=measure,
            calculator=calculator,
        )

    @override
    def _create_report_building_step(self, result_storage: IEfficiencyStorage) -> EfficiencyReportBuildingStep:
        """
        Create the report-building step.

        Parameters
        ----------
        result_storage : IEfficiencyStorage
            Efficiency result storage.

        Returns
        -------
        EfficiencyReportBuildingStep
            Configured report step.
        """
        return EfficiencyReportBuildingStep(
            report_name=self.experiment_data.name,
            result_storage=result_storage,
            results_path=self.experiment_data.results_path,
            with_chart=self.experiment_data.config.report_mode,
        )

    @override
    def _init_result_storage(self) -> AlchemyEfficiencyStorage:
        """
        Initialize the result storage.

        Returns
        -------
        AlchemyEfficiencyStorage
            Initialized storage.
        """
        storage_connection = self.experiment_data.config.storage_connection
        storage = AlchemyEfficiencyStorage(storage_connection)
        storage.init()
        return storage

    @override
    def _delete_sample_data(self, data_storage: IRandomValuesStorage) -> None:
        """
        Delete sample data.

        Parameters
        ----------
        data_storage : IRandomValuesStorage
            Random values storage.
        """
        ...

    @override
    def _delete_results_from_storage(self, result_storage: IDataStorage) -> None:
        """
        Delete previous results.

        Parameters
        ----------
        result_storage : IDataStorage
            Result storage.
        """
        ...