"""Reject equivalent criterion declarations during planning, before any cleanup."""

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from pysatl_experiment.cli.cli import cli


EXAMPLES = Path(__file__).parents[2] / "experiment_example/configs"
BAHADUR = "efficiency/bahadur_demo.json"


@pytest.mark.parametrize(
    "example",
    [
        BAHADUR,
        "power/normal_power.json",
        "critical_values/normal_critical_value.json",
        "time_complexity/normal_time_complexity.json",
    ],
)
def test_plan_rejects_equivalent_criteria_only_within_one_scenario(tmp_path: Path, example: str) -> None:
    config = json.loads((EXAMPLES / example).read_text(encoding="utf-8"))
    config.update(storage_connection="sqlite:///data.sqlite", reports=[])
    if example == BAHADUR:
        scenario = config["scenario"]
    else:
        scenario = config["scenarios"][0]
        config["scenarios"] = [scenario]
    scenario["criteria"] = [{"criterion_code": "RJ"}, {"criterion_code": "RJ", "parameters": {"weighted": False}}]
    path = tmp_path / "config.json"
    args = ["--registry", str(tmp_path / "registry.sqlite"), "plan", str(path), "--json"]
    path.write_text(json.dumps(config), encoding="utf-8")
    invalid = CliRunner().invoke(cli, args)
    assert invalid.exit_code != 0, invalid.output
    for token in (scenario["name"], "criteria[0]", "criteria[1]", "RJ"):
        assert token in invalid.output

    if example.startswith("time_complexity/"):
        scenario["criteria"][1]["parameters"]["weighted"] = True
    else:
        scenario["criteria"][1] = {"criterion_code": "SW"}
    if example != BAHADUR:
        config["scenarios"].append(dict(scenario, name="another"))
    path.write_text(json.dumps(config), encoding="utf-8")
    valid = CliRunner().invoke(cli, args)
    assert valid.exit_code == 0, valid.output
    assert not (tmp_path / "data.sqlite").exists()


@pytest.mark.parametrize("mode", ["reuse", "overwrite"])
def test_invalid_bahadur_run_keeps_existing_checkpoints(tmp_path: Path, mode: str) -> None:
    config = json.loads((EXAMPLES / BAHADUR).read_text(encoding="utf-8"))
    config.update(storage_connection="sqlite:///data.sqlite", reports=[], sample_sizes=[10, 20, 30, 40, 50])
    config["scenario"]["criteria"] = [{"criterion_code": "RJ"}]
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    args = ["--registry", str(tmp_path / "registry.sqlite"), "run", str(path), "--json"]
    with patch("pysatl_experiment.service.efficiency.p_value_calculation_step.tail_count", return_value=32):
        first = CliRunner().invoke(cli, args)
    assert first.exit_code == 0, first.output
    database = tmp_path / "data.sqlite"
    with sqlite3.connect(database) as db:
        results = db.execute("SELECT * FROM efficiency_result").fetchall()
        points = db.execute("SELECT * FROM efficiency_p_value ORDER BY point_id").fetchall()
    assert len(results) == 1 and len(points) == 5

    config["run_mode"] = mode
    config["scenario"]["criteria"].insert(0, {"criterion_code": "RJ", "parameters": {"weighted": False}})
    path.write_text(json.dumps(config), encoding="utf-8")
    with patch("pysatl_experiment.service.efficiency.p_value_calculation_step.tail_count") as calculate:
        invalid = CliRunner().invoke(cli, args)
        assert invalid.exit_code != 0 and "criteria[1]" in invalid.output, invalid.output
        calculate.assert_not_called()
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT * FROM efficiency_result").fetchall() == results
        assert db.execute("SELECT * FROM efficiency_p_value ORDER BY point_id").fetchall() == points
