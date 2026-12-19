"""Create, inspect, and recover user-editable configuration files."""

import json
from pathlib import Path

import click

from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.output import command_errors, emit_json
from pysatl_experiment.utils.storage_connection import public_snapshot


@click.command("init")
@click.argument("config", type=click.Path(path_type=Path, dir_okay=False))
@click.option("--type", "kind", default=None, help="Experiment type; selected in the wizard when omitted.")
@click.option("--name", default=None, help="Experiment name; defaults to the configuration filename stem.")
@click.option("--interactive", is_flag=True, help="Create settings with an arrow-key configuration wizard.")
@click.pass_obj
@command_errors
def init(application: CLIApplication, config: Path, kind: str | None, name: str | None, interactive: bool) -> None:
    """Create a validated starter CONFIG without registering or running an experiment."""
    if interactive:
        if application.wizard is None:
            raise click.UsageError("This CLI application does not provide an interactive wizard")
        destination = application.wizard.create(config, kind, name)
    else:
        if kind is None:
            raise click.UsageError("--type is required unless --interactive is used")
        content = application.configuration.draft(config, kind, name or config.stem)
        destination = application.configuration.create(config, content)
    click.echo(f"Configuration created: {destination}")
    click.echo("Review the settings, then use validate, plan, and run.")


@click.group("config")
def config_group() -> None:
    """Inspect configuration files and export historical snapshots."""


@config_group.command("show")
@click.argument("config", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def show_config(application: CLIApplication, config: Path, as_json: bool) -> None:
    """Show validated settings with resolved paths and explicit defaults."""
    validated = application.configuration.validate(config)
    emit_json(json.loads(public_snapshot(validated.model_dump_json())))


@config_group.command("export")
@click.argument("name")
@click.option("--execution", "execution_id", required=True, type=click.IntRange(min=1, max=2**128 - 1))
@click.option("--output", required=True, type=click.Path(path_type=Path, dir_okay=False))
@click.pass_obj
@command_errors
def export_config(application: CLIApplication, name: str, execution_id: int, output: Path) -> None:
    """Export a revalidated snapshot without changing its absolute paths or registration."""
    execution = application.inspection.execution(name, execution_id)
    destination = application.configuration.export_snapshot(execution.configuration_json, output)
    click.echo(f"Configuration exported: {destination}")
    click.echo(
        "The snapshot retains absolute paths. Review paths and experiment_name before registering or running it."
    )
