"""Discover registered kinds and available calculation and report components."""

import click

from pysatl_experiment.cli.cli_application import CLIApplication
from pysatl_experiment.cli.output import command_errors, emit_json, emit_table, record_payload
from pysatl_experiment.types.configuration.catalog_entry import CatalogEntry


def _show(entries: tuple[CatalogEntry, ...], as_json: bool) -> None:
    rows = [record_payload(entry) for entry in entries]
    if as_json:
        emit_json({"items": [row for row in rows]})
    else:
        emit_table(
            {"name": "Name", "hypothesis": "Hypothesis", "parameters": "Parameters", "description": "Description"}, rows
        )


@click.group("catalog")
def catalog() -> None:
    """List experiment kinds, criteria, generators, and report templates."""


@catalog.command("types")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def types(application: CLIApplication, as_json: bool) -> None:
    """List registered experiment kinds accepted by init and run."""
    _show(tuple(CatalogEntry(kind) for kind in application.commands.kinds), as_json)


@catalog.command("criteria")
@click.option("--hypothesis", default=None, help="Restrict criteria to this null-hypothesis family.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def criteria(application: CLIApplication, hypothesis: str | None, as_json: bool) -> None:
    """List criterion codes, constructor parameters, and descriptions."""
    _show(application.catalog.criteria(hypothesis), as_json)


@catalog.command("generators")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def generators(application: CLIApplication, as_json: bool) -> None:
    """List installed sample generators and their constructor parameters."""
    _show(application.catalog.generators(), as_json)


@catalog.command("templates")
@click.option("--json", "as_json", is_flag=True)
@click.pass_obj
@command_errors
def templates(application: CLIApplication, as_json: bool) -> None:
    """List bundled template names accepted by report configuration."""
    _show(application.catalog.templates(), as_json)
