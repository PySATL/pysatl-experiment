"""Exercise the complete documented workflow in isolated CLI processes."""

import json
import os
import shutil
import subprocess
import sysconfig
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine, text


PROJECT = Path(__file__).resolve().parents[2]
EXAMPLES = PROJECT / "experiment_example" / "configs"
CONFIG_PATHS = {
    "critical_value": Path("critical_values/normal_critical_value.yaml"),
    "power": Path("power/normal_power.yaml"),
    "efficiency": Path("efficiency/normal_control_efficiency.yaml"),
    "time_complexity": Path("time_complexity/normal_time_complexity.yaml"),
    "generation_only": Path("generation_only/normal_generation_only.yaml"),
}


def invoke(cwd: Path, registry: Path, *arguments: str, input_text: str | None = None) -> str:
    """Run the installed console script with a private registry and bounded time."""
    executable = shutil.which("experiment", path=sysconfig.get_path("scripts"))
    assert executable is not None, "Install the project before running the smoke test"
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [executable, "--registry", str(registry), *arguments],
        cwd=cwd,
        env=environment,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def load_example(kind: str) -> dict[str, Any]:
    """Load one documented YAML example without importing runtime components."""
    return yaml.safe_load((EXAMPLES / CONFIG_PATHS[kind]).read_text(encoding="utf-8"))


def prepare_configs(config_dir: Path) -> dict[str, tuple[Path, dict[str, Any]]]:
    """Create small but complete configurations for all built-in experiment kinds."""
    config_dir.mkdir(parents=True)
    critical = load_example("critical_value")
    critical.update(experiment_name="smoke_critical", storage_connection="sqlite:///data/shared.sqlite")
    critical["generate"].update(samples_count=40, sample_sizes=[8, 12, 16], write_batch_size=7)
    critical["scenarios"] = critical["scenarios"][:1]
    critical["scenarios"][0]["criteria"] = critical["scenarios"][0]["criteria"][:1]
    critical["execute"].update(
        significance_levels=[0.2], read_batch_size=7, write_batch_size=7, catalog_max_statistics=1000
    )
    critical["reports"][0].update(results_path="reports/critical", output_format="pdf")

    power = load_example("power")
    power.update(experiment_name="smoke_power", storage_connection="sqlite:///data/shared.sqlite")
    power["generate"].update(samples_count=40, sample_sizes=[8, 12, 16], write_batch_size=7)
    for scenario in power["scenarios"]:
        scenario["criteria"] = scenario["criteria"][:1]
    power["execute"].update(
        significance_levels=[0.2],
        calibration_min_samples=40,
        read_batch_size=7,
        write_batch_size=7,
        catalog_max_statistics=1000,
    )
    power["reports"][0].update(results_path="reports/power", output_format="html")

    efficiency = load_example("efficiency")
    efficiency.update(
        experiment_name="smoke_efficiency",
        storage_connection="sqlite:///data/shared.sqlite",
        power_experiment="smoke_power",
        significance_levels=[0.2],
    )
    efficiency["reports"][0].update(results_path="reports/efficiency", output_format="html")

    timing = load_example("time_complexity")
    timing.update(experiment_name="smoke_timing", storage_connection="sqlite:///data/timing.sqlite")
    timing["generate"].update(samples_count=2, sample_sizes=[8, 12], write_batch_size=2)
    timing["scenarios"] = timing["scenarios"][:1]
    timing["scenarios"][0]["criteria"] = timing["scenarios"][0]["criteria"][:1]
    timing["execute"].update(read_batch_size=2, write_batch_size=2)
    timing["execute"]["measurement"].update(
        warmup_calls=1,
        repeats_per_sample=1,
        target_block_duration_ms=1,
        process_runs=1,
        concurrent_measurements=1,
        order_window_size=10,
        calibration_max_calls=10000,
        calibration_max_attempts=10,
    )
    timing["reports"][0].update(results_path="reports/timing", output_format="html")

    generation = load_example("generation_only")
    generation.update(experiment_name="smoke_generation", storage_connection="sqlite:///data/generation.sqlite")
    generation["generate"].update(samples_count=3, sample_sizes=[8, 12], write_batch_size=2)

    values = {
        "critical_value": critical,
        "power": power,
        "efficiency": efficiency,
        "time_complexity": timing,
        "generation_only": generation,
    }
    prepared = {}
    for kind, config in values.items():
        path = config_dir / f"{kind}.yaml"
        path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
        prepared[kind] = (path, config)
    return prepared


def check_report(history: dict[str, Any], config: dict[str, Any]) -> None:
    """Verify report paths, formats, and file signatures from execution history."""
    reports = config.get("reports", [])
    assert len(history["report_paths"]) == len(reports)
    for raw_path, report_config in zip(history["report_paths"], reports, strict=True):
        report = Path(raw_path)
        assert report.suffix == f".{report_config['output_format']}"
        signature = b"%PDF-" if report.suffix == ".pdf" else b"<!DOC"
        with report.open("rb") as artifact:
            assert artifact.read(len(signature)) == signature


def scalar(database: Path, statement: str, **parameters: Any) -> int:
    """Read one counter through SQLAlchemy and close the connection immediately."""
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            return int(connection.execute(text(statement), parameters).scalar_one())
    finally:
        engine.dispose()


def power_result_ids(database: Path, execution_id: str) -> list[str]:
    """Return stable power bindings in a deterministic order."""
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT result_id FROM power_execution_result "
                    "WHERE experiment_name = 'smoke_power' AND execution_id = :execution_id "
                    "ORDER BY scenario_name, criterion_id, sample_size"
                ),
                {"execution_id": execution_id.zfill(39)},
            )
            return [row[0] for row in rows]
    finally:
        engine.dispose()


def test_full_experiment_smoke(tmp_path: Path) -> None:
    """Follow C1-C4 workflows from validation through reports, reuse, and deletion."""
    cwd = tmp_path / "caller"
    cwd.mkdir()
    registry = tmp_path / "registry.sqlite"
    config_dir = tmp_path / "workspace" / "configs"
    prepared = prepare_configs(config_dir)

    for kind, (path, _config) in prepared.items():
        validated = json.loads(invoke(cwd, registry, "validate", str(path), "--json"))
        assert validated["valid"] is True
        assert validated["experiment_type"] == kind
    assert not registry.exists()
    assert not (config_dir / "data").exists()
    assert not (config_dir / "reports").exists()

    first_runs: dict[str, dict[str, Any]] = {}
    expected_steps = {
        "critical_value": "calculate_critical_values",
        "power": "bind_power_results",
        "efficiency": "calculate_efficiency",
        "time_complexity": "measure_time",
        "generation_only": "generate",
    }
    for kind, (path, config) in prepared.items():
        original = path.read_bytes()
        registry_before = registry.read_bytes() if registry.exists() else None
        planned = json.loads(invoke(cwd, registry, "plan", str(path), "--json"))
        assert expected_steps[kind] in planned["order"]
        assert planned["total_assignments"] > 0
        assert path.read_bytes() == original
        assert (registry.read_bytes() if registry.exists() else None) == registry_before

        run = json.loads(invoke(cwd, registry, "run", str(path), "--json"))
        assert run["status"] == "succeeded"
        first_runs[kind] = run
        name = config["experiment_name"]
        history_page = json.loads(invoke(cwd, registry, "runs", "list", name, "--json"))
        assert any(item["execution_id"] == run["execution_id"] for item in history_page["items"])
        history = json.loads(invoke(cwd, registry, "runs", "show", name, run["execution_id"], "--json"))
        assert history["status"] == "succeeded"
        assert history["experiment_type"] == kind
        assert history["report_paths"] == run["report_paths"]
        check_report(history, config)

    shared = config_dir / "data" / "shared.sqlite"
    generation_db = config_dir / "data" / "generation.sqlite"
    timing_db = config_dir / "data" / "timing.sqlite"
    assert shared.is_file() and generation_db.is_file() and timing_db.is_file()
    assert scalar(generation_db, "SELECT COUNT(*) FROM generated_sample") == 6
    assert scalar(shared, "SELECT COUNT(*) FROM efficiency_result") == 1
    assert len(power_result_ids(shared, first_runs["power"]["execution_id"])) == 6

    repeated = json.loads(invoke(cwd, registry, "run", str(prepared["power"][0]), "--json"))
    assert repeated["status"] == "succeeded"
    assert repeated["execution_id"] != first_runs["power"]["execution_id"]
    assert power_result_ids(shared, repeated["execution_id"]) == power_result_ids(
        shared, first_runs["power"]["execution_id"]
    )

    timing_path, timing_config = prepared["time_complexity"]
    timing_config["run_mode"] = "overwrite"
    timing_path.write_text(yaml.safe_dump(timing_config, sort_keys=False), encoding="utf-8")
    overwrite_plan = json.loads(invoke(cwd, registry, "plan", str(timing_path), "--json"))
    assert overwrite_plan["order"][0] == "delete"
    assert "generate" in overwrite_plan["order"] and "measure_time" in overwrite_plan["order"]
    overwritten = json.loads(invoke(cwd, registry, "run", str(timing_path), "--json"))
    assert overwritten["status"] == "succeeded"
    assert overwritten["execution_id"] != first_runs["time_complexity"]["execution_id"]

    exported = tmp_path / "recovered-power.yaml"
    invoke(
        cwd,
        registry,
        "config",
        "export",
        "smoke_power",
        "--execution",
        first_runs["power"]["execution_id"],
        "--output",
        str(exported),
    )
    assert json.loads(invoke(cwd, registry, "validate", str(exported), "--json"))["valid"] is True

    generation_path = prepared["generation_only"][0]
    invoke(cwd, registry, "delete", "smoke_generation", input_text="y\n")
    assert not generation_path.exists()
    assert generation_db.is_file()
    registered = json.loads(invoke(cwd, registry, "list", "--json"))["items"]
    assert "smoke_generation" not in {item["experiment_name"] for item in registered}
    assert {"smoke_critical", "smoke_power", "smoke_efficiency", "smoke_timing"}.issubset(
        {item["experiment_name"] for item in registered}
    )
    assert list(cwd.iterdir()) == []
