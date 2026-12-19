"""Exercise the documented configurations through the CLI in isolated processes."""

import json
import os
import shutil
import subprocess
import sysconfig
from pathlib import Path

import pytest
import yaml


PROJECT = Path(__file__).resolve().parents[2]
EXAMPLES = PROJECT / "experiment_example" / "configs"
TIMING = Path("time_complexity/normal_time_complexity.yaml")
CALIBRATION = Path("critical_values/normal_critical_value.yaml")
POWER = Path("power/normal_power.yaml")
EFFICIENCY = Path("efficiency/normal_control_efficiency.yaml")


def invoke(cwd: Path, registry: Path, *arguments: str) -> str:
    """Run the installed console script with a private registry."""
    executable = shutil.which("experiment", path=sysconfig.get_path("scripts"))
    assert executable is not None, "Install the project before running the example tests"
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [executable, "--registry", str(registry), *arguments],
        cwd=cwd,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.parametrize(
    ("relative", "kind"),
    [
        (TIMING, "time_complexity"),
        (TIMING.with_suffix(".json"), "time_complexity"),
        (CALIBRATION, "critical_value"),
        (CALIBRATION.with_suffix(".json"), "critical_value"),
        (POWER, "power"),
        (POWER.with_suffix(".json"), "power"),
        (EFFICIENCY, "efficiency"),
        (Path("generation_only/normal_generation_only.yaml"), "generation_only"),
        (Path("generation_only/normal_generation_only.json"), "generation_only"),
    ],
)
def test_validate_documented_config(relative: Path, kind: str, tmp_path: Path) -> None:
    """Validate stock YAML and JSON documents without creating runtime state."""
    config = tmp_path / "workspace" / "configs" / relative
    config.parent.mkdir(parents=True)
    shutil.copyfile(EXAMPLES / relative, config)
    cwd = tmp_path / "caller"
    cwd.mkdir()
    registry = tmp_path / "registry.sqlite"

    result = json.loads(invoke(cwd, registry, "validate", str(config), "--json"))

    assert result["valid"] is True
    assert result["experiment_type"] == kind
    assert not registry.exists()
    assert list((tmp_path / "workspace").rglob("*.sqlite")) == []
    assert list(cwd.iterdir()) == []


@pytest.mark.parametrize(
    "relative_configs", [(TIMING,), (CALIBRATION, POWER, EFFICIENCY)], ids=["timing", "power-chain"]
)
def test_run_documented_configs(relative_configs: tuple[Path, ...], tmp_path: Path) -> None:
    """Run the example and recover its report paths from a later CLI process."""
    cwd = tmp_path / "caller"
    cwd.mkdir()
    registry = tmp_path / "registry.sqlite"
    for relative in relative_configs:
        config = tmp_path / "workspace" / "configs" / relative
        config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXAMPLES / relative, config)
        values = yaml.safe_load(config.read_text(encoding="utf-8"))
        if relative == TIMING:
            # Keep the calibrated protocol while limiting the number of measurements in CI.
            values["generate"]["samples_count"] = 2
            values["generate"]["sample_sizes"] = values["generate"]["sample_sizes"][:2]
            config.write_text(yaml.safe_dump(values), encoding="utf-8")

        planned = json.loads(invoke(cwd, registry, "plan", str(config), "--json"))
        assert "report" in planned["order"]
        run = json.loads(invoke(cwd, registry, "run", str(config), "--json"))
        assert run["status"] == "succeeded"
        history = json.loads(
            invoke(cwd, registry, "runs", "show", values["experiment_name"], run["execution_id"], "--json")
        )
        assert history["status"] == "succeeded"
        assert history["report_paths"] == run["report_paths"]
        assert len(history["report_paths"]) == len(values["reports"]) == 1

        report = Path(history["report_paths"][0])
        report_config = values["reports"][0]
        assert report.parent == (config.parent / report_config["results_path"]).resolve()
        assert report.suffix == f".{report_config['output_format']}"
        signature = b"%PDF-" if report.suffix == ".pdf" else b"<!DOC"
        with report.open("rb") as artifact:
            assert artifact.read(len(signature)) == signature
        connection = values["storage_connection"].removeprefix("sqlite:///")
        assert (config.parent / connection).is_file()

    assert list(cwd.iterdir()) == []
