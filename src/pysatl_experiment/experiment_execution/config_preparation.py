"""Persistence preparation performed only after configuration validation."""

from dataclasses import asdict, dataclass

from pysatl_experiment.configuration.experiment_config import ExperimentConfig, PowerExperimentConfig
from pysatl_experiment.configuration.models.run_mode import RunMode
from pysatl_experiment.experiment_execution.experiment_inputs import ExperimentInputs
from pysatl_experiment.experiment_execution.experiment_storages import ExperimentStorages
from pysatl_experiment.persistence.models.experiment import ExperimentModel, ExperimentQuery
from pysatl_experiment.persistence.models.random_values import RandomValuesAllQuery


@dataclass(frozen=True)
class ExperimentRunState:
    """Execution state kept outside the immutable configuration."""

    experiment_id: int
    generation_done: bool
    execution_done: bool


def experiment_query(config: ExperimentConfig) -> ExperimentQuery:
    """Map nested settings to the existing experiment storage schema."""
    sizes = config.execute.sample_sizes if isinstance(config, PowerExperimentConfig) else config.generate.sample_sizes
    return ExperimentQuery(
        experiment_type=config.experiment_type,
        storage_connection=config.storage_connection,
        run_mode=config.run_mode.value,
        report_mode=config.report.report_mode.value,
        hypothesis=config.execute.hypothesis,
        generator_type=config.generate.generator_type.value,
        executor_type=config.execute.executor_type.value,
        report_builder_type=config.report.report_builder_type.value,
        sample_sizes=sizes,
        monte_carlo_count=config.execute.monte_carlo_count,
        criteria={item.criterion_code: item.parameters for item in config.execute.criteria},
        alternatives={item.distribution_type: item.distribution_params for item in config.generate.distributions},
        significance_levels=config.execute.significance_levels,
        parallel_workers=config.execute.parallel_workers,
    )


def prepare_experiment(config: ExperimentConfig, storages: ExperimentStorages) -> ExperimentRunState:
    """Restore progress and apply run mode before any tasks are planned."""
    storage = storages.experiment
    config.report.results_path.mkdir(parents=True, exist_ok=True)
    query = experiment_query(config)
    existing = storage.get_data(query)
    overwrite = config.run_mode == RunMode.OVERWRITE
    if existing is None or overwrite:
        storage.insert_data(
            ExperimentModel(
                **asdict(query),
                is_generation_done=False,
                is_execution_done=False,
                is_report_building_done=False,
            )
        )
    experiment_id = storage.get_experiment_id(query)
    if experiment_id is None:
        raise ValueError("Registered experiment was not found in storage")
    if overwrite:
        inputs = ExperimentInputs(config)
        for generator in inputs.generators():
            for size in inputs.sample_sizes:
                storages.data.delete_all_data(
                    RandomValuesAllQuery(
                        generator_code=generator.code(),
                        sample_size=size,
                        experiment_name=config.experiment_name,
                        generator_parameters=generator.parameters(),
                    )
                )
        for result_query in inputs.result_queries():
            storages.result.delete_data(result_query)
    return ExperimentRunState(
        experiment_id=experiment_id,
        generation_done=bool(existing and existing.is_generation_done and not overwrite),
        execution_done=bool(existing and existing.is_execution_done and not overwrite),
    )
