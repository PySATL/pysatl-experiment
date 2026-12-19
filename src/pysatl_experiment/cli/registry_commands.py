"""Inspect and manage registered experiment identities."""

from pathlib import Path

import click
from pydantic import JsonValue
from sqlalchemy.engine import make_url

from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.output import command_errors, emit_cursor, emit_json, emit_table, record_payload


@click.command("register")
@click.argument("config", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.pass_obj
@command_errors
def register(application: CLIApplication, config: Path) -> None:
    """Register an existing CONFIG without executing it."""
    registration = application.registration.register(config)
    click.echo(f"Experiment registered: {registration.experiment_name}")


@click.command("list")
@click.option("--limit", type=click.IntRange(min=1), default=100, show_default=True)
@click.option("--cursor", default=None, help="Continuation cursor from the preceding page.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def list_experiments(application: CLIApplication, limit: int, cursor: str | None, as_json: bool) -> None:
    """List one page of registered experiments, ordered by name."""
    page = application.inspection.list(cursor=cursor, limit=limit)
    rows = [record_payload(item) for item in page.items]
    if as_json:
        emit_json({"items": [row for row in rows], "next_cursor": page.next_cursor})
    else:
        emit_table({"experiment_name": "Name", "experiment_type": "Type", "config_path": "Configuration"}, rows)
        emit_cursor(page.next_cursor)


@click.command("show")
@click.argument("name")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def show(application: CLIApplication, name: str, as_json: bool) -> None:
    """Show a registration and its most recently started execution."""
    registration = application.inspection.find(name)
    latest = application.inspection.latest(name)
    payload: dict[str, JsonValue] = {
        "registration": record_payload(registration),
        "latest_execution": record_payload(latest) if latest else None,
    }
    if as_json:
        emit_json(payload)
    else:
        click.echo(f"Experiment: {name} ({registration.experiment_type})")
        click.echo(f"Configuration: {registration.config_path}")
        click.echo(f"Database: {make_url(registration.storage_connection).render_as_string(hide_password=True)}")
        click.echo(
            f"Latest execution: {latest.execution_id} ({latest.status})" if latest else "No executions recorded."
        )


@click.command("delete")
@click.argument("name")
@click.pass_obj
@command_errors
def delete(application: CLIApplication, name: str) -> None:
    """Permanently delete owned database records, CONFIG, and registration after confirmation."""
    registration = application.deletion.find(name)
    click.echo(f"Experiment: {registration.experiment_name} ({registration.experiment_type})")
    click.echo(f"Configuration: {registration.config_path}")
    click.echo(f"Database: {make_url(registration.storage_connection).render_as_string(hide_password=True)}")
    click.echo("All experiment-owned database data and the configuration file will be deleted.")
    click.echo("Shared calibration catalog entries and generated report files will be preserved.")
    click.confirm("Delete this experiment?", default=False, abort=True)
    application.deletion.delete(registration)
    click.echo(f"Experiment deleted: {name}")
