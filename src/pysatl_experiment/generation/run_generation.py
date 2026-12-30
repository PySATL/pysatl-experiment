"""Run a generation-only configuration through the registered command handler."""

from pathlib import Path

from pysatl_experiment.factory.experiment_command_factory import ExperimentCommandFactory
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.types.execution.experiment_run_result import ExperimentRunResult


def run_generation(config: str | Path, *, registry_path: str | Path | None = None) -> ExperimentRunResult:
    """Run a JSON or YAML generation_only file with the CLI registration and reuse semantics."""
    loaded = ConfigLoader().load(config)
    commands = ExperimentCommandFactory(registry_path).create()
    return commands.get("generation_only").run(loaded)
