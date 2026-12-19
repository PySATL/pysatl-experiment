"""Thin command adapters for validation, plan inspection, and execution."""

import sys
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

import click
from pydantic import JsonValue

from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.output import command_errors, emit_json, emit_plan, emit_table


@click.command("validate")
@click.argument("config", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_obj
@command_errors
def validate(application: CLIApplication, config: Path, as_json: bool) -> None:
    """Validate CONFIG and resolve paths without creating experiment storage."""
    loaded = application.configuration.load(config)
    validated = application.commands.select(loaded).validate(loaded)
    if as_json:
        emit_json(
            {"valid": True, "experiment_name": validated.experiment_name, "experiment_type": validated.experiment_type}
        )
    else:
        click.echo(f"Valid configuration: {validated.experiment_name} ({validated.experiment_type})")


@click.command("plan")
@click.argument("config", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option("--environment-id", default=None, help="Timing environment identity, as for run.")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.pass_obj
@command_errors
def plan(application: CLIApplication, config: Path, environment_id: str | None, as_json: bool) -> None:
    """Show planned step assignments by reading existing checkpoints."""
    loaded = application.configuration.load(config)
    commands = application.commands if environment_id is None else application.commands_for_environment(environment_id)
    with commands.select(loaded).plan(loaded) as prepared:
        counts = Counter(item.step_id for item in prepared.items)
        steps: list[JsonValue] = [{"step": step, "assignments": count} for step, count in counts.items()]
        # Preserve full plan order, including interleaved uses of one step, in JSON.
        if as_json:
            emit_plan(steps, (item.step_id for item in prepared.items), len(prepared.items))
        else:
            click.echo("Planned step assignments (counts are tasks, not observations):")
            emit_table(
                {"step": "Step", "assignments": "Assignments"},
                [{"step": step, "assignments": count} for step, count in counts.items()],
            )
            click.echo("Plan inspection does not execute work. Run rebuilds the plan from current storage state.")


@click.command("run")
@click.argument("config", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option("--environment-id", default=None, help="Explicit timing environment identity for result reuse.")
@click.option("--json", "as_json", is_flag=True, help="Emit the outcome as JSON; diagnostics go to stderr.")
@click.pass_obj
@command_errors
def run(application: CLIApplication, config: Path, environment_id: str | None, as_json: bool) -> None:
    """Run CONFIG, creating a new execution even when saved data is reused."""
    loaded = application.configuration.load(config)
    commands = application.commands if environment_id is None else application.commands_for_environment(environment_id)
    with redirect_stdout(sys.stderr):
        result = commands.select(loaded).run(loaded)
    if as_json:
        emit_json(
            {
                "execution_id": str(result.execution_id),
                "status": result.status,
                "report_paths": [str(path) for path in result.report_paths],
            }
        )
    else:
        click.echo(f"Experiment succeeded: {result.execution_id}")
        for path in result.report_paths:
            click.echo(str(path))
