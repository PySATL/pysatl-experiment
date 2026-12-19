"""Consistent terminal and machine-readable presentation."""

import json
import logging
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict
from functools import wraps
from typing import ParamSpec, TypeVar, cast

import click
from jinja2 import TemplateError
from pydantic import JsonValue
from sqlalchemy.exc import SQLAlchemyError

from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.exception.experiment_execution_error import ExperimentExecutionError
from pysatl_experiment.exception.measurement_error import MeasurementError
from pysatl_experiment.exception.report_render_error import ReportRenderError
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.types.configuration.catalog_entry import CatalogEntry
from pysatl_experiment.utils.storage_connection import public_connection, public_error, public_snapshot


Parameters = ParamSpec("Parameters")
ResultT = TypeVar("ResultT")


def command_errors(function: Callable[Parameters, ResultT]) -> Callable[Parameters, ResultT]:
    """Translate expected framework and infrastructure failures into CLI errors."""

    @wraps(function)
    def wrapped(*args: Parameters.args, **kwargs: Parameters.kwargs) -> ResultT:
        try:
            return function(*args, **kwargs)
        except (
            ConfigReadError,
            ConfigValidationError,
            ExperimentExecutionError,
            MeasurementError,
            ReportRenderError,
            SQLAlchemyError,
            sqlite3.Error,
            TemplateError,
            ValueError,
            TypeError,
            OSError,
        ) as error:
            logging.getLogger(__name__).debug("Command failed", exc_info=True)
            raise click.ClickException(str(error)) from error

    return wrapped


def record_payload(record: ExperimentRegistration | ExperimentExecution | CatalogEntry) -> dict[str, JsonValue]:
    """Serialize detached records with exact string identifiers and masked DB passwords."""
    values = cast(dict[str, JsonValue], json.loads(json.dumps(asdict(record), default=str)))
    if isinstance(record, ExperimentRegistration):
        values["storage_connection"] = public_connection(record.storage_connection)
    if isinstance(record, ExperimentExecution):
        values["execution_id"] = str(record.execution_id)
        values["configuration_json"] = public_snapshot(record.configuration_json)
        if record.error:
            values["error"] = public_error(record.error, record.configuration_json)
    return values


def emit_json(value: JsonValue) -> None:
    """Emit a single JSON document on stdout."""
    click.echo(json.dumps(value, indent=2, ensure_ascii=False))


def emit_table(columns: Mapping[str, str], rows: Sequence[Mapping[str, JsonValue]]) -> None:
    """Print selected fields without truncating identifiers needed by subsequent commands."""
    cells = [tuple(columns.values()), *(tuple(str(row.get(key, "")) for key in columns) for row in rows)]
    widths = [max(len(row[index]) for row in cells) for index in range(len(columns))]
    for row in cells:
        click.echo("  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)).rstrip())


def emit_cursor(cursor: str | None) -> None:
    """Keep pagination hints out of machine-readable stdout."""
    if cursor is not None:
        click.echo(f"Next page: --cursor {cursor}", err=True)


def emit_plan(steps: Sequence[JsonValue], order: Iterable[str], total: int) -> None:
    """Stream long plan orders without rebuilding the task population in memory."""
    click.echo('{"steps": ' + json.dumps(steps, ensure_ascii=False) + ', "order": [', nl=False)
    separator = ""
    for step in order:
        click.echo(separator + json.dumps(step), nl=False)
        separator = ", "
    click.echo('], "total_assignments": ' + str(total) + "}")
