"""Real PostgreSQL transactions and complete CLI lifecycles in isolated test schemas."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from click.testing import CliRunner, Result
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from pysatl_experiment.cli import cli
from pysatl_experiment.persistence.models import GeneratedSample, GeneratedSampleKey
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.types import Sample


@pytest.fixture
def postgres_connection() -> Iterator[str]:
    configured = os.environ.get("PYSATL_TEST_POSTGRES_URL")
    if configured is None:
        pytest.skip("Set PYSATL_TEST_POSTGRES_URL to run real PostgreSQL checks")
    engine = create_engine(configured)
    schema = f"experiment_test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"})
        yield url.render_as_string(hide_password=False)
    finally:
        try:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        finally:
            engine.dispose()


def invoke(tmp_path: Path, *arguments: str, input_text: str | None = None) -> Result:
    return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *arguments], input=input_text)


def configuration(tmp_path: Path, connection: str, kind: str) -> Path:
    source = tmp_path / "experiment.json"
    result = invoke(tmp_path, "init", str(source), "--type", kind)
    assert result.exit_code == 0, result.output
    values = json.loads(source.read_text())
    values["experiment_name"] = "postgres"
    values["storage_connection"] = connection
    values["generate"] = {"seed": 42, "samples_count": 4, "sample_sizes": [8]}
    values["reports"][0]["output_format"] = "html"
    if kind == "power":
        values["execute"]["calibration_min_samples"] = 4
        values["execute"]["catalog_max_statistics"] = 100
    elif kind == "time_complexity":
        values["execute"]["measurement"].update(mode="single_call", warmup_calls=0, repeats_per_sample=1)
        values["execute"]["measurement"].pop("target_block_duration_ms", None)
    source.write_text(json.dumps(values))
    return source


@pytest.mark.parametrize("kind", ["critical_value", "power", "time_complexity"])
def test_postgres_run_reuse_overwrite_history_and_owned_deletion(
    tmp_path: Path, postgres_connection: str, kind: str
) -> None:
    source = configuration(tmp_path, postgres_connection, kind)
    inspected = invoke(tmp_path, "plan", str(source), "--json")
    assert inspected.exit_code == 0, inspected.output
    assert not (tmp_path / "registry.sqlite").exists()
    outcomes = []
    for _ in range(2):
        result = invoke(tmp_path, "run", str(source), "--json")
        assert result.exit_code == 0, result.output
        outcomes.append(json.loads(result.stdout))
    assert outcomes[0]["execution_id"] != outcomes[1]["execution_id"]
    shown = invoke(tmp_path, "runs", "show", "postgres", outcomes[0]["execution_id"], "--json")
    assert shown.exit_code == 0, shown.output
    saved = make_url(json.loads(shown.stdout)["configuration"]["storage_connection"])
    assert saved.password is None
    assert saved.query == make_url(postgres_connection).query
    paths = [Path(path) for result in outcomes for path in result["report_paths"]]
    assert len(set(paths)) == len(paths) and all(path.is_file() for path in paths)
    values = json.loads(source.read_text())
    values["run_mode"] = "overwrite"
    source.write_text(json.dumps(values))
    overwritten = invoke(tmp_path, "run", str(source), "--json")
    assert overwritten.exit_code == 0, overwritten.output
    history = invoke(tmp_path, "runs", "list", "postgres", "--json")
    assert history.exit_code == 0, history.output
    records = json.loads(history.stdout)["items"]
    assert len(records) == 3 and all(record["status"] == "succeeded" for record in records)
    sessions = SQLAlchemySessionManager(postgres_connection)
    try:
        samples = SQLAlchemyGeneratedSampleDAO(sessions)
        foreign = GeneratedSample(GeneratedSampleKey("other", "series", 2, 0), Sample(np.array([1.0, 2.0])))
        samples.write_batch([foreign])
        deleted = invoke(tmp_path, "delete", "postgres", input_text="y\n")
        assert deleted.exit_code == 0, deleted.output
        assert samples.count(GeneratedSampleQuery(experiment_name="postgres")) == 0
        assert samples.read_batch(GeneratedSampleQuery(experiment_name="other")).items == (foreign,)
    finally:
        sessions.close()
    assert not source.exists() and all(path.is_file() for path in paths)


def test_postgres_conflicting_batch_rolls_back_and_identical_writes_are_idempotent(postgres_connection: str) -> None:
    sessions = SQLAlchemySessionManager(postgres_connection)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        samples = SQLAlchemyGeneratedSampleDAO(sessions)
        original = GeneratedSample(GeneratedSampleKey("same", "series", 2, 0), Sample(np.array([1.0, 2.0])))
        samples.write_batch([original])
        samples.write_batch([original])
        new = GeneratedSample(GeneratedSampleKey("same", "series", 2, 1), Sample(np.array([3.0, 4.0])))
        conflict = GeneratedSample(original.key, Sample(np.array([5.0, 6.0])))
        with pytest.raises(ValueError, match="Conflicting"):
            samples.write_batch([new, conflict])
        assert samples.read_batch(GeneratedSampleQuery(experiment_name="same")).items == (original,)
    finally:
        sessions.close()


def test_postgres_runtime_failure_preserves_failed_history(tmp_path: Path, postgres_connection: str) -> None:
    source = configuration(tmp_path, postgres_connection, "critical_value")
    values = json.loads(source.read_text())
    values["scenarios"][0]["criteria"][0]["criterion_code"] = "missing-criterion"
    source.write_text(json.dumps(values))
    result = invoke(tmp_path, "run", str(source))
    assert result.exit_code != 0
    history = invoke(tmp_path, "runs", "list", "postgres", "--json")
    assert history.exit_code == 0, history.output
    records = json.loads(history.stdout)["items"]
    assert len(records) == 1 and records[0]["status"] == "failed"
