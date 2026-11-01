"""Public boundary from JSON input to configured experiment factories."""

from pathlib import Path

from pysatl_experiment.configuration.experiment_configuration_new import ExperimentConfig
from pysatl_experiment.configuration.loader import read_raw_experiment_config
from pysatl_experiment.configuration.validation import validate_experiment_config
from pysatl_experiment.experiment_execution.dependencies import check_experiment_dependencies
from pysatl_experiment.experiment_execution.experiment_factory import (
    AbstractExperimentFactory,
    CriticalValueExperimentFactory,
    PowerExperimentFactory,
    TimeComplexityExperimentFactory,
)
from pysatl_experiment.experiment_execution.experiment_steps import ExperimentSteps


EXPERIMENT_FACTORIES: dict[str, type[AbstractExperimentFactory]] = {
    "critical_value": CriticalValueExperimentFactory,
    "power": PowerExperimentFactory,
    "time_complexity": TimeComplexityExperimentFactory,
}


def get_experiment_factory(experiment_type: str) -> AbstractExperimentFactory:
    """Select a factory for a validated experiment discriminator."""
    factory_type = EXPERIMENT_FACTORIES.get(experiment_type)
    if factory_type is None:
        raise ValueError(f"Unsupported experiment type: {experiment_type}")
    return factory_type()


def build_experiment(config: ExperimentConfig) -> ExperimentSteps:
    """Check external dependencies and pass the prepared config to its factory."""
    check_experiment_dependencies(config)
    factory = get_experiment_factory(config.experiment_type)
    return factory.create_experiment_steps(config)


def build_experiment_from_json(path: str | Path) -> ExperimentSteps:
    """Load, validate and assemble an experiment without running its steps."""
    raw = read_raw_experiment_config(path)
    config = validate_experiment_config(raw)
    return build_experiment(config)
