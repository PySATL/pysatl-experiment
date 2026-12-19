"""Full CLI execution from a different working directory and repeated runs."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from pysatl_experiment.cli.cli import cli
from pysatl_experiment.persistence.models import GeneratedSampleKey, TimeComplexityResult, TimeComplexityResultKey
from pysatl_experiment.persistence.queries import GeneratedSampleQuery, TimeComplexityResultQuery
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyExperimentExecutionDAO,
    SQLAlchemySessionManager,
    SQLAlchemyTimeComplexityResultDAO,
)


def test_cli_runs_reports_reuses_results_and_overwrites_only_target(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[2]
    config_directory = tmp_path / "workspace"
    config_directory.mkdir()
    (config_directory / "custom.html").write_text("Custom report {{ report_name }}", encoding="utf-8")
    data = {
        "experiment_type": "time_complexity",
        "experiment_name": "experiment",
        "run_mode": "reuse",
        "storage_connection": "sqlite:///data/results.sqlite",
        "generate": {"seed": 42, "samples_count": 2, "sample_sizes": [8]},
        "scenarios": [
            {"name": "normal", "distribution": {"distribution_type": "normal"}, "criteria": [{"criterion_code": "SW"}]}
        ],
        "execute": {"measurement": {"mode": "single_call", "warmup_calls": 0, "repeats_per_sample": 1}},
        "reports": [
            {"template": "tc_template", "results_path": "reports", "report_mode": "without-chart"},
            {"template_path": "custom.html", "results_path": "reports", "report_mode": "without-chart"},
        ],
    }
    config = config_directory / "config.json"
    config.write_text(json.dumps(data), encoding="utf-8")
    environment = dict(
        os.environ, PYTHONPATH=str(project / "src"), PYSATL_EXPERIMENT_REGISTRY=str(tmp_path / "registry.sqlite")
    )

    def run() -> tuple[int, tuple[Path, ...]]:
        completed = subprocess.run(
            [sys.executable, "-m", "pysatl_experiment", "run", str(config), "--environment-id", "cli-test", "--json"],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "succeeded"
        return int(payload["execution_id"]), tuple(Path(path) for path in payload["report_paths"])

    first_run = run()
    originals = {path: path.read_bytes() for path in (config_directory / "reports").glob("*.html")}
    assert len(originals) == 2
    sessions = SQLAlchemySessionManager(f"sqlite:///{config_directory / 'data/results.sqlite'}")
    try:
        dao = SQLAlchemyTimeComplexityResultDAO(sessions)
        query = TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="experiment"))
        initial = dao.read_batch(query).items
        assert len(initial) == 2
        reuse_run = run()
        assert dao.read_batch(query).items == initial
        stale = TimeComplexityResult(
            TimeComplexityResultKey(GeneratedSampleKey("experiment", "stale", 8, 0), "stale", "stale", 0, 0), 99, 1
        )
        other = TimeComplexityResult(
            TimeComplexityResultKey(GeneratedSampleKey("other", "series", 8, 0), "criterion", "protocol", 0, 0), 100, 1
        )
        dao.write_batch([stale, other])
        data["run_mode"] = "overwrite"
        config.write_text(json.dumps(data), encoding="utf-8")
        overwrite_run = run()
        assert dao.count(query) == 2
        assert stale not in dao.read_batch(query).items
        assert dao.count(TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="other"))) == 1
        history = SQLAlchemyExperimentExecutionDAO(sessions).read_batch("experiment").items
        assert len(history) == 3
        assert {item.execution_id: item.report_paths for item in history} == dict((first_run, reuse_run, overwrite_run))
        assert all(item.status == "succeeded" and item.report_paths for item in history)
        paths = [path for item in history for path in item.report_paths]
        assert len(paths) == len(set(paths)) == 6
        assert set(paths) == set((config_directory / "reports").glob("*.html"))
        for item in history:
            assert len(item.report_paths) == 2
            assert all(path.is_file() for path in item.report_paths)
        assert all(path.read_bytes() == content for path, content in originals.items())
        assert sorted(json.loads(item.configuration_json)["run_mode"] for item in history) == [
            "overwrite",
            "reuse",
            "reuse",
        ]
    finally:
        sessions.close()


def test_unknown_kind_fails_without_creating_storage(tmp_path: Path) -> None:
    source = tmp_path / "config.json"
    source.write_text('{"experiment_type":"unknown"}', encoding="utf-8")
    result = CliRunner().invoke(cli, ["run", str(source)])
    assert result.exit_code != 0
    assert "Unregistered experiment type" in result.output
    assert list(tmp_path.iterdir()) == [source]


def test_cli_failure_exposes_identifier_and_preserves_failed_history(tmp_path: Path) -> None:
    source = tmp_path / "failure.json"
    source.write_text(
        json.dumps(
            {
                "experiment_type": "time_complexity",
                "experiment_name": "failure",
                "run_mode": "reuse",
                "storage_connection": "sqlite:///history.sqlite",
                "generate": {"seed": 1, "samples_count": 1, "sample_sizes": [8]},
                "scenarios": [
                    {
                        "name": "normal",
                        "distribution": {"distribution_type": "normal"},
                        "criteria": [{"criterion_code": "SW"}],
                    }
                ],
                "execute": {"measurement": {"mode": "single_call", "concurrent_measurements": 2}},
                "reports": [],
            }
        ),
        encoding="utf-8",
    )
    result = CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), "run", str(source)])
    assert result.exit_code != 0
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'history.sqlite'}")
    try:
        history = SQLAlchemyExperimentExecutionDAO(sessions).read_batch("failure").items
        assert len(history) == 1 and history[0].status == "failed"
        assert history[0].error is not None and "Concurrent measurements" in history[0].error
        assert str(history[0].execution_id) in result.output
    finally:
        sessions.close()


@pytest.mark.parametrize("kind", ["critical_value", "power"])
def test_other_cli_kinds_persist_attempts(tmp_path: Path, kind: str) -> None:
    scenario: dict[str, str | dict[str, str] | list[dict[str, str]]] = {
        "name": "normal",
        "distribution": {"distribution_type": "normal"},
        "criteria": [{"criterion_code": "SW"}],
    }
    if kind == "power":
        scenario["hypothesis"] = {"distribution_type": "normal"}
    data = {
        "experiment_type": kind,
        "experiment_name": kind,
        "run_mode": "reuse",
        "storage_connection": "sqlite:///history.sqlite",
        "generate": {"seed": 1, "samples_count": 2, "sample_sizes": [8]},
        "scenarios": [scenario],
        "execute": {"significance_levels": [0.05]},
        "reports": [],
    }
    source = tmp_path / "config.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    result = CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), "run", str(source)])
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'history.sqlite'}")
    try:
        records = SQLAlchemyExperimentExecutionDAO(sessions).read_batch(kind).items
        assert len(records) == 1
        assert records[0].experiment_type == kind
        assert result.exit_code == 0, result.output
        assert records[0].status == "succeeded"
    finally:
        sessions.close()
