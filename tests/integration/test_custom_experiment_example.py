"""The documented extension runs from outside the repository working directory."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text


SCRIPT = Path(__file__).resolve().parents[2] / "experiment_example/custom_experiment/integer_sum.py"


def invoke(directory: Path, *arguments: str, input_text: str | None = None) -> str:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--registry", str(directory / "registry.sqlite"), *arguments],
        cwd=directory,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    if arguments[0] == "run":
        assert "Experiment" in result.stderr
        assert "Done" in result.stderr or "No work" in result.stderr
        assert "Experiment" not in result.stdout
    return result.stdout


def test_documented_extension_lifecycle(tmp_path: Path) -> None:
    config = tmp_path / "demo.json"
    database = tmp_path / "results.sqlite"
    invoke(tmp_path, "init", str(config), "--type", "integer_sum")
    invoke(tmp_path, "validate", str(config))
    initial_plan = json.loads(invoke(tmp_path, "plan", str(config), "--json"))
    assert initial_plan["order"] == ["calculate"]
    assert not database.exists()
    assert not (tmp_path / "registry.sqlite").exists()
    assert json.loads(invoke(tmp_path, "run", str(config), "--json"))["status"] == "succeeded"
    assert json.loads(invoke(tmp_path, "plan", str(config), "--json"))["order"] == []
    invoke(tmp_path, "run", str(config), "--json")
    history = json.loads(invoke(tmp_path, "runs", "list", "demo", "--json"))
    assert len(history["items"]) == 2
    assert all(item["status"] == "succeeded" for item in history["items"])

    values = json.loads(config.read_text())
    values["upper_bound"] = 20
    config.write_text(json.dumps(values))
    invoke(tmp_path, "run", str(config), "--json")
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            assert list(
                connection.execute(
                    text("SELECT upper_bound, total FROM example_integer_sum_result ORDER BY upper_bound")
                )
            ) == [(10, 55), (20, 210)]
        invoke(tmp_path, "delete", "demo", input_text="y\n")
        assert not config.exists()
        assert database.exists()
        with engine.connect() as connection:
            for table in ("example_integer_sum_result", "experiment_execution", "experiment_identity"):
                assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
    finally:
        engine.dispose()


@pytest.mark.parametrize("upper_bound", [0, -1, 1_000_001, True])
def test_invalid_example_config_has_no_storage_side_effects(tmp_path: Path, upper_bound: int | bool) -> None:
    config = tmp_path / "invalid.json"
    config.write_text(
        json.dumps(
            {
                "experiment_name": "invalid",
                "experiment_type": "integer_sum",
                "storage_connection": "sqlite:///results.sqlite",
                "upper_bound": upper_bound,
            }
        )
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--registry", str(tmp_path / "registry.sqlite"), "validate", str(config)],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode != 0
    assert "upper_bound" in result.stderr
    assert not (tmp_path / "results.sqlite").exists()
    assert not (tmp_path / "registry.sqlite").exists()


def test_standalone_example_shows_help_without_arguments(tmp_path: Path) -> None:
    """Let a direct script launch discover the example commands successfully."""
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Usage: integer_sum.py" in result.stdout
    assert "run" in result.stdout
    assert list(tmp_path.iterdir()) == []
