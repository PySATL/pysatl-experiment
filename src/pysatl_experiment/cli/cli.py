"""Compose a replaceable CLI application and register thin command adapters."""

from collections.abc import Callable
from pathlib import Path

import click

from pysatl_experiment.cli.catalog_commands import catalog
from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.configuration_commands import config_group, init
from pysatl_experiment.cli.execution_commands import plan, run, validate
from pysatl_experiment.cli.history_commands import runs
from pysatl_experiment.cli.output import command_errors
from pysatl_experiment.cli.registry_commands import delete, list_experiments, register, show
from pysatl_experiment.factory.cli_application_factory import CLIApplicationFactory
from pysatl_experiment.loggers import setup_exception_logging, setup_logging


def _default_registry_path() -> Path:
    return Path.home() / ".pysatl-experiment" / "registry.sqlite"


def _configure_logging(context: click.Context, level: str, destination: Path | None) -> None:
    """Initialize structured logging for the CLI lifetime.

    File logs (when ``--log-file`` is given) are machine-readable JSON; the
    console keeps the human-readable format. Uncaught exceptions are routed
    into the logging system via ``sys.excepthook``.
    """
    setup_exception_logging()
    setup_logging({}, level=level, filename=str(destination) if destination is not None else None)


def create_cli(application_factory: Callable[[Path], CLIApplication] | None = None) -> click.Group:
    """Create a command tree with an injectable composition root for extensions."""
    build_application = application_factory if application_factory is not None else CLIApplicationFactory().create

    @click.group(name="experiment")
    @click.version_option(package_name="pysatl-experiment")
    @click.option(
        "--registry",
        type=click.Path(path_type=Path, dir_okay=False),
        default=_default_registry_path,
        envvar="PYSATL_EXPERIMENT_REGISTRY",
        help="Path to the user-level experiment registry.",
    )
    @click.option(
        "--log-level",
        type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], case_sensitive=False),
        default="WARNING",
        show_default=True,
    )
    @click.option("--log-file", type=click.Path(path_type=Path, dir_okay=False), default=None)
    @click.pass_context
    @command_errors
    def application(context: click.Context, registry: Path, log_level: str, log_file: Path | None) -> None:
        """Configure, inspect, and run statistical experiments."""
        _configure_logging(context, log_level.upper(), log_file)
        context.obj = build_application(registry)

    for command in (init, validate, plan, run, register, list_experiments, show, delete, config_group, runs, catalog):
        application.add_command(command)
    return application


cli = create_cli()
