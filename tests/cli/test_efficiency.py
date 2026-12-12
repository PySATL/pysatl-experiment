"""Exercise efficiency against real power results through the public CLI."""

import json
import sqlite3
from pathlib import Path

from click.testing import CliRunner, Result

from pysatl_experiment.cli.cli import cli


def test_efficiency_reuses_and_overwrites_its_results_without_touching_power(tmp_path: Path) -> None:
    def invoke(*arguments: str, input_text: str | None = None) -> Result:
        return CliRunner().invoke(cli, ["--registry", str(tmp_path / "registry.sqlite"), *arguments], input=input_text)

    power = tmp_path / "power.json"
    efficiency = tmp_path / "efficiency.json"
    initialized = invoke("init", str(efficiency), "--type", "efficiency")
    assert initialized.exit_code == 0, initialized.output
    config = json.loads(efficiency.read_text(encoding="utf-8"))
    config.update(power_experiment="power", scenario="uniform", min_power=0, storage_connection="sqlite:///data.sqlite")
    config["reports"].append({**config["reports"][0], "output_format": "pdf", "report_mode": "with-chart"})
    efficiency.write_text(json.dumps(config), encoding="utf-8")
    result = invoke("plan", str(efficiency), "--json")
    assert result.exit_code != 0
    assert "successful latest execution" in result.output
    assert not (tmp_path / "data.sqlite").exists()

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
                        "name": "uniform",
                        "hypothesis": {"distribution_type": "normal"},
                        "distribution": {"distribution_type": "uniform"},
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
    for mode in ("reuse", "reuse", "overwrite"):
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
            assert len(json.loads(rows[0][1])["points"]) == 3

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
    assert "Missing saved power result for uniform/SW, n=" in missing.output

    config["measure"] = "bahadur"
    efficiency.write_text(json.dumps(config), encoding="utf-8")
    unsupported = invoke("validate", str(efficiency))
    assert unsupported.exit_code != 0
    assert "Unsupported bahadur/numeric" in unsupported.output
