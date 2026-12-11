"""Tests for the efficiency measure configuration option."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from pysatl_experiment.cli.commands.configure import configure


BASE_ARGS = [
    "my-test-experiment",
    "-s",
    "23",
    "-c",
    "154",
    "-h",
    "normal",
    "-con",
    "sqlite:///pysatl.sqlite",
]


@pytest.fixture
def runner() -> CliRunner:
    """Fixture to create a CliRunner instance."""
    return CliRunner()


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists")
def test_measure_with_invalid_value(
    is_experiment_exists: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Checks that an unknown measure is rejected by click."""
    invalid_measure = "this-is-not-a-measure"

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "efficiency", "-cr", "KS", "-m", invalid_measure])

    assert result.exit_code == 2
    assert "Invalid value" in result.output
    assert invalid_measure in result.output
    is_experiment_exists.assert_not_called()
    save_experiment_config.assert_not_called()


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.read_experiment_data")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists", return_value=True)
@pytest.mark.parametrize("valid_measure", ["hl", "bahadur"])
def test_measure_with_valid_value(
    is_experiment_exists: MagicMock,
    read_experiment_data: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
    valid_measure: str,
) -> None:
    """Checks that a known measure is stored in the configuration."""
    initial_config = {"hypothesis": "normal"}
    read_experiment_data.return_value = {"name": "my-test-experiment", "config": initial_config}

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "efficiency", "-cr", "KS", "-m", valid_measure])

    assert result.exit_code == 0
    assert result.exception is None
    assert initial_config["measure"] == valid_measure
    save_experiment_config.assert_called_once_with("my-test-experiment", initial_config)


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.read_experiment_data")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists", return_value=True)
def test_measure_rejected_for_non_efficiency(
    is_experiment_exists: MagicMock,
    read_experiment_data: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Checks that measure is rejected for non-efficiency experiments."""
    initial_config = {"hypothesis": "normal"}
    read_experiment_data.return_value = {"name": "my-test-experiment", "config": initial_config}

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "power", "-cr", "KS", "-m", "hl"])

    assert result.exit_code == 2
    assert "Measure is only supported" in result.output
    save_experiment_config.assert_not_called()
