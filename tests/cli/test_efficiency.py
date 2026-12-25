"""Exercise efficiency against real power results through the public CLI."""

import json
import sqlite3
from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from pysatl_experiment.cli.cli import cli


@pytest.mark.parametrize("family", ["uniform", "normal"])
def test_efficiency_reuses_and_overwrites_its_results_without_touching_power(tmp_path: Path, family: str) -> None:
    def invoke(*arguments: str, input_text: str | None = None) -> Result:
        return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *arguments], input=input_text)

    power = tmp_path / "power.json"
    efficiency = tmp_path / "efficiency.json"
    initialized = invoke("init", str(efficiency), "--type", "efficiency")
    assert initialized.exit_code == 0, initialized.output
    config = json.loads(efficiency.read_text(encoding="utf-8"))
    config.update(power_experiment="power", scenario=family, min_power=0, storage_connection="sqlite:///data.sqlite")
    config["reports"].append({**config["reports"][0], "output_format": "pdf", "report_mode": "with-chart"})
    efficiency.write_text(json.dumps(config), encoding="utf-8")
    result = invoke("plan", str(efficiency), "--json")
    assert result.exit_code != 0
    assert "successful latest execution" in result.output
    assert not (tmp_path / "data.sqlite").exists()

    alternative = {
        "distribution_type": family,
        "distribution_params": {"mean": 1, "var": 1} if family == "normal" else {},
    }
    power.write_text(
        json.dumps(
            {
                "experiment_type": "power",
                "experiment_name": "power",
                "run_mode": "reuse",
                "storage_connection": "sqlite:///data.sqlite",
                "generate": {"seed": 42, "samples_count": 200, "sample_sizes": [8, 12, 16]},
                "scenarios": [
                    {
                        "name": family,
                        "hypothesis": {"distribution_type": "normal", "distribution_params": {"mean": 0, "var": 1}},
                        "distribution": alternative,
                        "criteria": [{"criterion_code": "SW"}],
                    }
                ],
                "execute": {"significance_levels": [0.05], "calibration_min_samples": 200},
            }
        ),
        encoding="utf-8",
    )
    run = invoke("run", str(power), "--json")
    assert run.exit_code == 0, run.output
    source_execution_id = json.loads(run.stdout)["execution_id"]

    planned = invoke("plan", str(efficiency), "--json")
    assert planned.exit_code == 0, planned.output
    assert json.loads(planned.stdout)["order"] == ["calculate_efficiency", "report", "report"]
    for index, mode in enumerate(("reuse", "reuse", "overwrite")):
        config["run_mode"] = mode
        efficiency.write_text(json.dumps(config), encoding="utf-8")
        run = invoke("run", str(efficiency), "--json")
        assert run.exit_code == 0, run.output
        html, pdf = map(Path, json.loads(run.stdout)["report_paths"])
        assert f"Execution {source_execution_id}" in html.read_text(encoding="utf-8")
        assert pdf.read_bytes().startswith(b"%PDF-")
        with sqlite3.connect(tmp_path / "data.sqlite") as database:
            rows = database.execute("SELECT source_execution_id, estimate_json FROM efficiency_result").fetchall()
            assert len(rows) == 1 and rows[0][0] == source_execution_id
            estimate = json.loads(rows[0][1])
            assert len(estimate["points"]) == 3
            report = html.read_text(encoding="utf-8")
            assert "delta method estimates Monte Carlo uncertainty with fixed calibration" in report
            if family == "normal" and index != 1:
                assert estimate["analytic"] == 0.5
                assert "KL(H₀ || H₁) = 0.5" in report
            else:
                assert estimate.get("analytic") is None
                assert "KL(H₀ || H₁)" not in report
            if index == 0:
                # Simulate a result saved before analytic references were introduced.
                estimate.pop("analytic")
                database.execute("UPDATE efficiency_result SET estimate_json = ?", (json.dumps(estimate),))

    with sqlite3.connect(tmp_path / "data.sqlite") as database:
        power_rows = database.execute("SELECT * FROM power_result ORDER BY result_id").fetchall()
    deleted = invoke("delete", "efficiency", input_text="y\n")
    assert deleted.exit_code == 0, deleted.output
    assert not efficiency.exists() and power.exists()
    with sqlite3.connect(tmp_path / "data.sqlite") as database:
        assert database.execute("SELECT * FROM efficiency_result").fetchall() == []
        assert database.execute("SELECT * FROM power_result ORDER BY result_id").fetchall() == power_rows

    efficiency.write_text(json.dumps(config), encoding="utf-8")
    with sqlite3.connect(tmp_path / "data.sqlite") as database:
        database.execute("DELETE FROM power_result WHERE result_id = ?", (power_rows[0][1],))
    missing = invoke("plan", str(efficiency), "--json")
    assert missing.exit_code != 0
    assert f"Missing saved power result for {family}/SW, n=" in missing.output

    config["measure"] = "unknown"
    efficiency.write_text(json.dumps(config), encoding="utf-8")
    unsupported = invoke("validate", str(efficiency))
    assert unsupported.exit_code != 0
    assert "Unsupported unknown/numeric" in unsupported.output
