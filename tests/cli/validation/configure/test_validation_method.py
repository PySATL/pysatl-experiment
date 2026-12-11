"""Tests for the efficiency computation method configuration option."""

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
def test_method_with_invalid_value(
    is_experiment_exists: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Checks that an unknown computation method is rejected by click."""
    invalid_method = "this-is-not-a-method"

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "efficiency", "-cr", "KS", "-meth", invalid_method])

    assert result.exit_code == 2
    assert "Invalid value" in result.output
    assert invalid_method in result.output
    is_experiment_exists.assert_not_called()
    save_experiment_config.assert_not_called()


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.read_experiment_data")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists", return_value=True)
@pytest.mark.parametrize("valid_method", ["numeric", "analytic"])
def test_method_with_valid_value(
    is_experiment_exists: MagicMock,
    read_experiment_data: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
    valid_method: str,
) -> None:
    """Checks that a known computation method is stored in the configuration."""
    initial_config = {"hypothesis": "normal"}
    read_experiment_data.return_value = {"name": "my-test-experiment", "config": initial_config}

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "efficiency", "-cr", "KS", "-meth", valid_method])

    assert result.exit_code == 0
    assert result.exception is None
    assert initial_config["method"] == valid_method
    save_experiment_config.assert_called_once_with("my-test-experiment", initial_config)


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.read_experiment_data")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists", return_value=True)
def test_method_rejected_for_non_efficiency(
    is_experiment_exists: MagicMock,
    read_experiment_data: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Checks that method is rejected for non-efficiency experiments."""
    initial_config = {"hypothesis": "normal"}
    read_experiment_data.return_value = {"name": "my-test-experiment", "config": initial_config}

    result = runner.invoke(configure, [*BASE_ARGS, "-expt", "power", "-cr", "KS", "-meth", "numeric"])

    assert result.exit_code == 2
    assert "Computation method is only supported" in result.output
    save_experiment_config.assert_not_called()
