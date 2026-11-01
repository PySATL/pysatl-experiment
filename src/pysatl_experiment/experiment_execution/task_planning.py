"""Find missing generation and execution tasks without changing persisted data."""

import random
from dataclasses import dataclass

from pysatl_criterion import DistributionType
from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionQuery
from pysatl_criterion.utils.generator import get_available_generator

from pysatl_experiment.configuration.experiment_config import ExperimentConfig, PowerExperimentConfig
from pysatl_experiment.experiment_execution.config_preparation import ExperimentRunState
from pysatl_experiment.experiment_execution.experiment_inputs import ExperimentInputs
from pysatl_experiment.experiment_execution.experiment_storages import ExperimentStorages
from pysatl_experiment.experiment_execution.step.execution_step.critical_value.critical_value_execution_step import (
    CriticalValueStepData,
)
from pysatl_experiment.experiment_execution.step.execution_step.power.power_execution_step import PowerStepData
from pysatl_experiment.experiment_execution.step.execution_step.time_complexity.time_complexity_execution_step import (
    TimeComplexityStepData,
)
from pysatl_experiment.experiment_execution.step.generation_step.generation_step_context import GenerationData
from pysatl_experiment.persistence.models.power import PowerQuery
from pysatl_experiment.persistence.models.random_values import IRandomValuesStorage, RandomValuesAllQuery
from pysatl_experiment.persistence.models.time_complexity import TimeComplexityQuery


@dataclass(frozen=True)
class ExperimentTaskPlan:
    """Prepared tasks; None disables an already completed step."""

    generation: list[GenerationData] | None
    execution: list[CriticalValueStepData] | list[PowerStepData] | list[TimeComplexityStepData] | None


def plan_generation(config: ExperimentConfig, data_storage: IRandomValuesStorage) -> list[GenerationData]:
    """Schedule only the samples missing from storage."""
    inputs = ExperimentInputs(config)
    count = (
        config.execute.monte_carlo_count if isinstance(config, PowerExperimentConfig) else config.generate.samples_count
    )
    tasks = []
    for distribution, generator in zip(config.generate.distributions, inputs.generators(), strict=True):
        for size in inputs.sample_sizes:
            query = RandomValuesAllQuery(
                generator_code=generator.code(),
                sample_size=size,
                experiment_name=config.experiment_name,
                generator_parameters=generator.parameters(),
            )
            missing = max(0, count - data_storage.get_rvs_count(query))
            has_ranges = any(isinstance(value, list) for value in distribution.distribution_params.values())
            if has_ranges:
                for _ in range(missing):
                    parameters = {
                        name: (random.uniform(*value) if isinstance(value, list) else value)  # noqa: S311
                        for name, value in distribution.distribution_params.items()
                    }
                    tasks.append(
                        GenerationData(
                            generator=get_available_generator(
                                DistributionType(distribution.distribution_type), parameters
                            ),
                            sample_size=size,
                            samples_count=1,
                        )
                    )
            elif missing:
                tasks.append(GenerationData(generator=generator, sample_size=size, samples_count=missing))
    return tasks


def plan_critical_value_tasks(
    experiment_config: ExperimentConfig, storages: ExperimentStorages, state: ExperimentRunState
) -> ExperimentTaskPlan:
    """Plan unfinished critical value work using saved results."""
    generation = None if state.generation_done else plan_generation(experiment_config, storages.data)
    if state.execution_done:
        return ExperimentTaskPlan(generation=generation, execution=None)
    inputs = ExperimentInputs(experiment_config)
    config = experiment_config.execute
    monte_carlo_count = config.monte_carlo_count
    result_storage = storages.result
    criteria_config = inputs.criteria_config()

    step_config: list[CriticalValueStepData] = []
    for criterion_config in criteria_config:
        for sample_size in inputs.sample_sizes:
            query = LimitDistributionQuery(
                criterion_code=criterion_config.criterion_code,
                criterion_parameters=criterion_config.criterion.parameters,
                sample_size=sample_size,
                monte_carlo_count=monte_carlo_count,
            )
            result = result_storage.get_data(query)
            if result is None:
                statistics = criterion_config.statistics_class_object
                step_data = CriticalValueStepData(
                    statistics=statistics,
                    sample_size=sample_size,
                    criterion_parameters=criterion_config.criterion.parameters,
                )
                step_config.append(step_data)

    return ExperimentTaskPlan(generation=generation, execution=step_config)


def plan_power_tasks(
    experiment_config: ExperimentConfig, storages: ExperimentStorages, state: ExperimentRunState
) -> ExperimentTaskPlan:
    """Plan unfinished power work using saved results."""
    generation = None if state.generation_done else plan_generation(experiment_config, storages.data)
    if state.execution_done:
        return ExperimentTaskPlan(generation=generation, execution=None)
    inputs = ExperimentInputs(experiment_config)
    config = experiment_config.execute
    monte_carlo_count = config.monte_carlo_count
    result_storage = storages.result
    criteria_config = inputs.criteria_config()

    step_config: list[PowerStepData] = []
    for criterion_config in criteria_config:
        for sample_size in inputs.sample_sizes:
            for alternative in inputs.alternatives:
                for significance_level in config.significance_levels:
                    query = PowerQuery(
                        criterion_code=criterion_config.criterion_code,
                        criterion_parameters=criterion_config.criterion.parameters,
                        sample_size=sample_size,
                        monte_carlo_count=monte_carlo_count,
                        alternative_code=alternative.distribution_type,
                        alternative_parameters=alternative.parameters,
                        significance_level=significance_level,
                    )
                    result = result_storage.get_data(query)
                    if result is None:
                        statistics = criterion_config.statistics_class_object
                        step_data = PowerStepData(
                            statistics=statistics,
                            sample_size=sample_size,
                            criterion_parameters=criterion_config.criterion.parameters,
                            alternative=alternative,
                            significance_level=significance_level,
                        )
                        step_config.append(step_data)

    return ExperimentTaskPlan(generation=generation, execution=step_config)


def plan_time_complexity_tasks(
    experiment_config: ExperimentConfig, storages: ExperimentStorages, state: ExperimentRunState
) -> ExperimentTaskPlan:
    """Plan unfinished time complexity work using saved results."""
    generation = None if state.generation_done else plan_generation(experiment_config, storages.data)
    if state.execution_done:
        return ExperimentTaskPlan(generation=generation, execution=None)
    inputs = ExperimentInputs(experiment_config)
    config = experiment_config.execute
    monte_carlo_count = config.monte_carlo_count
    result_storage = storages.result
    criteria_config = inputs.criteria_config()

    step_config: list[TimeComplexityStepData] = []
    for criterion_config in criteria_config:
        for sample_size in inputs.sample_sizes:
            query = TimeComplexityQuery(
                experiment_name=experiment_config.experiment_name,
                criterion_code=criterion_config.criterion_code,
                criterion_parameters=criterion_config.criterion.parameters,
                sample_size=sample_size,
                samples_count=monte_carlo_count,
            )
            result = result_storage.get_data(query)
            if result is None:
                statistics = criterion_config.statistics_class_object
                step_data = TimeComplexityStepData(
                    statistics=statistics,
                    sample_size=sample_size,
                    criterion_parameters=criterion_config.criterion.parameters,
                )
                step_config.append(step_data)

    return ExperimentTaskPlan(generation=generation, execution=step_config)
