"""Inspection and recovery commands for individual execution attempts."""

import json

import click

from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.output import command_errors, emit_cursor, emit_json, emit_table, record_payload
from pysatl_experiment.utils.storage_connection import public_snapshot


@click.group("runs")
def runs() -> None:
    """Inspect execution history or recover interrupted attempts."""


@runs.command("list")
@click.argument("name")
@click.option("--limit", type=click.IntRange(min=1), default=100, show_default=True)
@click.option("--cursor", default=None)
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def list_runs(application: CLIApplication, name: str, limit: int, cursor: str | None, as_json: bool) -> None:
    """List one page of attempts, ordered by execution identifier."""
    page = application.inspection.runs(name, cursor=cursor, limit=limit)
    rows = []
    for item in page.items:
        row = record_payload(item)
        row.pop("configuration_json")
        row.pop("error")
        row["duration_seconds"] = (item.finished_at - item.started_at).total_seconds() if item.finished_at else None
        rows.append(row)
    if as_json:
        emit_json({"items": [row for row in rows], "next_cursor": page.next_cursor})
    else:
        emit_table(
            {
                "execution_id": "Execution ID",
                "started_at": "Started",
                "status": "Status",
                "duration_seconds": "Duration (s)",
            },
            rows,
        )
        emit_cursor(page.next_cursor)


@runs.command("show")
@click.argument("name")
@click.argument("execution_id", type=click.IntRange(min=1, max=2**128 - 1))
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def show_run(application: CLIApplication, name: str, execution_id: int, as_json: bool) -> None:
    """Show the configuration snapshot, outcome, artifacts, and traceback of an attempt."""
    execution = application.inspection.execution(name, execution_id)
    payload = record_payload(execution)
    payload["configuration"] = json.loads(public_snapshot(execution.configuration_json))
    payload.pop("configuration_json")
    if as_json:
        emit_json(payload)
    else:
        click.echo(f"Execution: {execution.execution_id}")
        click.echo(f"Experiment: {name} ({execution.experiment_type})")
        click.echo(f"Status: {execution.status}")
        click.echo(f"Started: {execution.started_at.isoformat()}")
        click.echo(f"Finished: {execution.finished_at.isoformat() if execution.finished_at else 'unfinished'}")
        click.echo("Configuration snapshot:")
        emit_json(payload["configuration"])
        for path in execution.report_paths:
            click.echo(f"Report: {path}")
        if execution.error:
            click.echo(payload["error"])


@runs.command("recover")
@click.argument("name")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def recover_runs(application: CLIApplication, name: str, as_json: bool) -> None:
    """Mark interrupted attempts under the original registration and lock as failed."""
    result = application.recovery.recover(name)
    if as_json:
        emit_json({"recovered": result.recovered, "skipped": result.skipped})
    else:
        click.echo(
            f"Recovered {result.recovered} interrupted runs. "
            f"Skipped {result.skipped} running attempts without verified ownership."
        )
