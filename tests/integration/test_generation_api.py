"""Exercise the public generation API against temporary SQLite storage."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import closing
from pathlib import Path

import pytest
from click.testing import CliRunner
from pytest_mock import MockerFixture

from pysatl_experiment.cli import cli
from pysatl_experiment.exception import ConfigValidationError
from pysatl_experiment.generation import LabelledSample, iter_labelled_samples, run_generation
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemySessionManager


def _config(tmp_path: Path, *, count: int = 3, seed: int = 42) -> Path:
    path = tmp_path / "training.json"
    data = {
        "experiment_type": "generation_only",
        "experiment_name": "training",
        "storage_connection": "sqlite:///samples.sqlite",
        "run_mode": "reuse",
        "generate": {"seed": seed, "sample_sizes": [12, 8], "samples_count": count},
        "distribution": {
            "distribution_type": "normal",
            "distribution_params": {"mean": {"type": "random_uniform", "low": 1, "high": 3}, "var": 1},
        },
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_generation_round_trip_and_reuse(tmp_path: Path) -> None:
    path = _config(tmp_path)
    registry = tmp_path / "registry.sqlite"
    assert run_generation(path, registry_path=registry).status == "succeeded"
    rows = list(iter_labelled_samples(path, batch_size=2))
    assert [(r.key.sample_size, r.key.sample_index) for r in rows] == [(size, i) for size in (12, 8) for i in range(3)]
    assert all(r.distribution_type == "normal" and r.key.experiment_name == "training" for r in rows)
    assert all(1 <= dict(r.parameters)["mean"] <= 3 and dict(r.parameters)["var"] == 1 for r in rows)
    assert all(r.sample.size == r.key.sample_size and not r.sample.values.flags.writeable for r in rows)
    _config(tmp_path, count=4)
    assert run_generation(path, registry_path=registry).status == "succeeded"
    more = list(iter_labelled_samples(path, sample_size=12, batch_size=1))
    assert len(more) == 4
    assert [r.sample_seed for r in more[:3]] == [r.sample_seed for r in rows[:3]]
    assert more[0].sample.values.tolist() == rows[0].sample.values.tolist()
    _config(tmp_path, count=1, seed=43)
    with pytest.raises(ValueError, match="Incomplete series"):
        list(iter_labelled_samples(path))
    assert run_generation(path, registry_path=registry).status == "succeeded"
    current = list(iter_labelled_samples(path))
    assert len(current) == 2
    assert current[0].key.series_id != rows[0].key.series_id
    _config(tmp_path, count=1)
    assert [r.key for r in iter_labelled_samples(path)] == [rows[0].key, rows[3].key]


def test_read_only_and_invalid_filters(tmp_path: Path) -> None:
    path = _config(tmp_path)
    with pytest.raises(ValueError, match="Incomplete series"):
        list(iter_labelled_samples(path))
    with pytest.raises(ValueError, match="sample_size"):
        list(iter_labelled_samples(path, sample_size=10))
    with pytest.raises(ValueError, match="batch_size"):
        list(iter_labelled_samples(path, batch_size=0))
    assert not (tmp_path / "samples.sqlite").exists()


def test_read_rejects_gap_across_pages(tmp_path: Path) -> None:
    path = _config(tmp_path, count=5)
    run_generation(path, registry_path=tmp_path / "registry.sqlite")
    with closing(sqlite3.connect(tmp_path / "samples.sqlite")) as connection, connection:
        connection.execute("DELETE FROM generated_sample WHERE sample_size = 12 AND sample_index = 2")
    rows = iter_labelled_samples(path, sample_size=12, batch_size=2)
    assert [next(rows).key.sample_index for _ in range(2)] == [0, 1]
    with pytest.raises(ValueError, match="Incomplete series"):
        next(rows)


def test_early_close_releases_inspection_resources(tmp_path: Path, mocker: MockerFixture) -> None:
    path = _config(tmp_path)
    run_generation(path, registry_path=tmp_path / "registry.sqlite")
    close = mocker.spy(SQLAlchemySessionManager, "close")
    rows = iter_labelled_samples(path, batch_size=1)
    assert isinstance(rows, Generator)
    with closing(rows):
        assert next(rows).key.sample_index == 0
        close.assert_not_called()
    close.assert_called_once()


def test_python_and_cli_share_registry_locks_and_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _config(tmp_path)
    registry = tmp_path / "env.sqlite"
    locks = tmp_path / "locks"
    monkeypatch.setenv("PYSATL_EXPERIMENT_REGISTRY", str(registry))
    monkeypatch.setenv("PYSATL_EXPERIMENT_LOCK_DIRECTORY", str(locks))
    first = run_generation(path)
    assert registry.is_file()
    assert list(locks.glob("*.sqlite"))
    before = list(iter_labelled_samples(path))
    assert all(isinstance(row, LabelledSample) for row in before)

    runner = CliRunner()
    second = runner.invoke(cli, ["--registry", str(registry), "run", str(path), "--json"])
    assert second.exit_code == 0, second.output
    assert list(iter_labelled_samples(path)) == before
    history = runner.invoke(cli, ["runs", "list", "training", "--json"])
    assert history.exit_code == 0, history.output
    rows = json.loads(history.stdout)["items"]
    assert len(rows) == 2
    assert {str(row["execution_id"]) for row in rows} == {
        str(first.execution_id),
        json.loads(second.stdout)["execution_id"],
    }
    assert all(row["status"] == "succeeded" for row in rows)


def test_explicit_registry_overrides_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fallback = tmp_path / "fallback.sqlite"
    registry = tmp_path / "explicit.sqlite"
    monkeypatch.setenv("PYSATL_EXPERIMENT_REGISTRY", str(fallback))
    run_generation(str(_config(tmp_path)), registry_path=str(registry))
    assert registry.is_file()
    assert not fallback.exists()


def test_run_generation_rejects_another_registered_kind(tmp_path: Path) -> None:
    source = tmp_path / "power.yaml"
    registry = tmp_path / "registry.sqlite"
    result = CliRunner().invoke(cli, ["--registry", str(registry), "init", str(source), "--type", "power"])
    assert result.exit_code == 0, result.output
    with pytest.raises(ConfigValidationError):
        run_generation(source, registry_path=registry)
    assert not registry.exists()
