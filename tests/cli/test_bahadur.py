"""Run Bahadur through the public CLI with an isolated registry and database."""

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner, Result
from pydantic import ValidationError

from pysatl_experiment.cli.cli import cli
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig


def test_bahadur_lifecycle(tmp_path: Path) -> None:
    def invoke(*args: str, answer: str | None = None) -> Result:
        return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *args], input=answer)

    path = tmp_path / "demo.json"
    example = Path(__file__).parents[2] / "experiment_example/configs/efficiency/bahadur_demo.json"
    config = json.loads(example.read_text(encoding="utf-8"))
    config["storage_connection"] = "sqlite:///demo.sqlite"
    config["reports"][0]["results_path"] = "reports"
    config["reports"].append({**config["reports"][0], "output_format": "html"})
    config["samples_count"] = 300
    config["sample_sizes"] = list(range(100, 551, 50))
    config["scenario"]["distribution"]["distribution_params"]["mean"] = 0.16
    path.write_text(json.dumps(config), encoding="utf-8")
    plan = invoke("plan", str(path), "--json")
    assert plan.exit_code == 0, plan.output
    assert json.loads(plan.stdout)["total_assignments"] == 24
    database = tmp_path / "demo.sqlite"
    assert not database.exists()

    def run() -> list[Path]:
        path.write_text(json.dumps(config), encoding="utf-8")
        result = invoke("run", str(path), "--json")
        assert result.exit_code == 0, (result.exception, result.output)
        return [Path(p) for p in json.loads(result.stdout)["report_paths"]]

    pdf, html = run()
    assert pdf.read_bytes().startswith(b"%PDF-")
    rendered = html.read_text(encoding="utf-8")
    for item in ("Bahadur", "KS", "CVM", "95% CI", "data:image/png;base64,"):
        assert item in rendered
    assert "Empirical power" not in rendered and "analytic" not in rendered
    with sqlite3.connect(database) as db:
        rows = db.execute("SELECT estimate_json FROM efficiency_result").fetchall()
        assert len(rows) == 2
        for row in rows:
            estimate = json.loads(row[0])
            assert len(estimate["points"]) == 10
            assert estimate["model"] in ("linear", "log")
            assert estimate["rho"] > 0
            assert estimate["points"][0]["samples_count"] == 300
        assert db.execute("SELECT count(*) FROM efficiency_p_value").fetchone()[0] == 20

    config["reports"] = [{**config["reports"][1], "report_mode": "without-chart"}]
    with patch.object(IndexedSampleGenerator, "generate", side_effect=AssertionError("unexpected regeneration")):
        (html,) = run()
        assert "data:image" not in html.read_text(encoding="utf-8")
    config["scenario"]["distribution"]["distribution_params"]["mean"] = 0.17
    run()
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT count(*) FROM efficiency_p_value").fetchone()[0] == 40
        assert db.execute("SELECT count(*) FROM efficiency_result").fetchone()[0] == 4
    config["run_mode"] = "overwrite"
    run()
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT count(*) FROM efficiency_p_value").fetchone()[0] == 20
        assert db.execute("SELECT count(*) FROM efficiency_result").fetchone()[0] == 2
    deleted = invoke("delete", "bahadur_demo", answer="y\n")
    assert deleted.exit_code == 0, deleted.output
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT count(*) FROM efficiency_p_value").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM efficiency_result").fetchone()[0] == 0


def test_validate_inputs_and_distinguish_variants(tmp_path: Path) -> None:
    example = Path(__file__).resolve().parents[2] / "experiment_example/configs/efficiency/bahadur_demo.json"
    config = json.loads(example.read_text(encoding="utf-8"))
    path = tmp_path / "demo.json"
    config.update(storage_connection="sqlite:///data.sqlite", reports=[])

    def plan() -> Result:
        path.write_text(json.dumps(config), encoding="utf-8")
        return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), "plan", str(path), "--json"])

    config["sample_sizes"] = [20, 30, 40, 50, 50]
    assert plan().exit_code != 0
    config["sample_sizes"] = [20, 30, 40, 50, 60]
    config["scenario"]["criteria"][0]["parameters"]["parameters"]["mean"] = 1
    assert plan().exit_code != 0
    config["scenario"]["criteria"] = [{"criterion_code": code} for code in ("SW", "WATSON", "KUIPER", "AD")]
    result = plan()
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["total_assignments"] == 24
    assert not (tmp_path / "data.sqlite").exists()


def test_shared_efficiency_config_round_trip() -> None:
    example = Path(__file__).resolve().parents[2] / "experiment_example/configs/efficiency/bahadur_demo.json"
    bahadur = json.loads(example.read_text(encoding="utf-8"))
    for name in ("seed", "sample_sizes", "samples_count", "reports"):
        del bahadur[name]
    config = EfficiencyExperimentConfig.model_validate(bahadur)
    assert config.sample_sizes == list(range(1000, 10001, 1000))
    assert (config.samples_count, config.seed) == (10000, 42)
    assert not {"power_experiment", "significance_levels", "min_power"} & config.model_dump().keys()
    assert EfficiencyExperimentConfig.model_validate_json(config.model_dump_json()) == config

    power = {
        "experiment_name": "efficiency",
        "storage_connection": "sqlite:///demo.sqlite",
        "scenario": "shift",
        "power_experiment": "power",
        "significance_levels": ["0.05"],
    }
    config = EfficiencyExperimentConfig.model_validate(power)
    assert config.measure == "hl"
    assert not {"seed", "sample_sizes", "samples_count"} & config.model_dump().keys()
    assert EfficiencyExperimentConfig.model_validate_json(config.model_dump_json()) == config

    for invalid in (
        dict(bahadur, power_experiment="power"),
        dict(bahadur, significance_levels=["0.05"]),
        dict(bahadur, scenario="shift"),
        dict(power, sample_sizes=[10, 20, 30, 40, 50]),
        dict(power, power_experiment=None),
        dict(power, power_experiment="efficiency"),
        dict(power, significance_levels=None),
        dict(power, significance_levels=["0.05", "0.05"]),
    ):
        with pytest.raises(ValidationError):
            EfficiencyExperimentConfig.model_validate(invalid)


def test_zero_slope_is_stored_and_reported_on_reuse(tmp_path: Path) -> None:
    from pypdf import PdfReader

    example = Path(__file__).parents[2] / "experiment_example/configs/efficiency/bahadur_demo.json"
    config = json.loads(example.read_text(encoding="utf-8"))
    config.update(storage_connection="sqlite:///zero.sqlite", samples_count=12800, sample_sizes=list(range(10, 61, 10)))
    config["scenario"]["criteria"] = config["scenario"]["criteria"][:1]
    report = dict(config["reports"][0], results_path="reports", report_mode="without-chart")
    config["reports"] = [report, dict(report, output_format="html")]
    path = tmp_path / "zero.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    args = ["--registry", str(tmp_path / "registry.sqlite"), "run", str(path), "--json"]
    with patch("pysatl_experiment.service.efficiency.p_value_calculation_step.tail_count", return_value=32) as count:
        first = CliRunner().invoke(cli, args)
        assert first.exit_code == 0, (first.exception, first.output)
        assert count.call_count == 6
    with sqlite3.connect(tmp_path / "zero.sqlite") as db:
        (payload,) = db.execute("SELECT estimate_json FROM efficiency_result").fetchone()
        estimate = json.loads(payload)
        assert estimate["rho"] == 0.0
        assert estimate["standard_error"] is None
        assert estimate["confidence_interval"] is None
    with patch("pysatl_experiment.service.efficiency.p_value_calculation_step.tail_count", side_effect=AssertionError):
        reused = CliRunner().invoke(cli, args)
        assert reused.exit_code == 0, (reused.exception, reused.output)
    pdf, html = map(Path, json.loads(reused.stdout)["report_paths"])
    text = html.read_text(encoding="utf-8")
    assert "<td>0</td>" in text
    assert text.count("<td>N/A</td>") == 2
    assert "A zero slope" in text
    assert "A zero slope" in PdfReader(pdf).pages[0].extract_text()
