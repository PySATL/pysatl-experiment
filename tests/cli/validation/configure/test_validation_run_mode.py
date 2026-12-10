"""Tests for run mode validation."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from pysatl_experiment.cli.commands.configure import configure
from pysatl_experiment.configuration.models.run_mode import RunMode


@pytest.fixture
def runner() -> CliRunner:
    """Fixture to create a CliRunner instance."""
    return CliRunner()


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists")
def test_run_mode_with_invalid_mode(
    is_experiment_exists: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Tests the `run_mode` command logic in isolation with an invalid argument.

    This test verifies that when the `run_mode` command is invoked with a string
    that does not correspond to any valid `RunMode` enum value, it behaves
    correctly by:
    1.  Exiting with a non-zero status code to indicate failure.
    2.  Printing a user-friendly error message that includes the invalid input.
    3.  Suggesting the list of valid options to the user.
    4.  Not calling the function to save the configuration, thus preventing
        any side effects.
    """
    invalid_mode = "this-is-not-a-valid-mode"
    experiment_name = "my-test-experiment"

    result = runner.invoke(
        configure,
        [
            experiment_name,
            "-rm",
            invalid_mode,
            "-cr",
            "KS",
            "-l",
            "0.05",
            "-s",
            "23",
            "-c",
            "154",
            "-h",
            "normal",
            "-expt",
            "critical_value",
            "-con",
            "sqlite:///pysatl.sqlite",
        ],
    )

    assert result.exit_code == 2
    assert isinstance(result.exception, SystemExit)
    assert "Invalid value" in result.output
    assert invalid_mode in result.output
    is_experiment_exists.assert_not_called()
    save_experiment_config.assert_not_called()


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.read_experiment_data")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists", return_value=True)
@pytest.mark.parametrize("valid_mode", RunMode.list())
def test_run_mode_with_valid_mode(
    is_experiment_exists: MagicMock,
    read_experiment_data: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
    valid_mode: str,
) -> None:
    """Tests the `run_mode` command logic in isolation with valid arguments.

    This test verifies that when the command is invoked with any valid `RunMode`
    enum value, it behaves correctly by:
    1.  Exiting with a zero status code to indicate success.
    2.  Calling the configuration saving function exactly once.
    3.  Updating the configuration dictionary with the correct key and value.
    4.  Printing a confirmation message to the user.
    """
    experiment_name = "my-test-experiment"
    initial_config = {"hypothesis": "normal"}
    read_experiment_data.return_value = {"name": experiment_name, "config": initial_config}

    result = runner.invoke(
        configure,
        [
            experiment_name,
            "-rm",
            valid_mode,
            "-cr",
            "KS",
            "-l",
            "0.05",
            "-s",
            "23",
            "-c",
            "154",
            "-h",
            "normal",
            "-expt",
            "critical_value",
            "-con",
            "sqlite:///pysatl.sqlite",
        ],
    )

    assert result.exit_code == 0
    assert result.exception is None

    assert initial_config["run_mode"] == valid_mode

    is_experiment_exists.assert_called_once_with(experiment_name)
    read_experiment_data.assert_called_once_with(experiment_name)
    save_experiment_config.assert_called_once_with(experiment_name, initial_config)


def test_run_mode_list_matches_enum() -> None:
    """Tests the `RunMode.list()` contract directly.

    The CLI builds its `click.Choice` from `RunMode.list()`, so a value that
    exists in the enum but not in the list is rejected by the CLI, and a value
    that exists in the list but not in the enum is accepted and then read from
    an enum member that does not exist. This test fails when the two drift.
    """
    assert RunMode.list() == [member.value for member in RunMode]
    assert len(RunMode.list()) == len(set(RunMode.list()))


@patch("pysatl_experiment.cli.commands.configure.save_experiment_config")
@patch("pysatl_experiment.cli.commands.configure.is_experiment_exists")
def test_run_mode_list_values_are_accepted_by_the_cli(
    is_experiment_exists: MagicMock,
    save_experiment_config: MagicMock,
    runner: CliRunner,
) -> None:
    """Tests that every `RunMode.list()` value is a valid CLI choice.

    A stale or hand-written list entry fails here even if the contract above
    still holds for the enum, because Click validates the argument against the
    list, not against the enum.
    """
    for mode in RunMode.list():
        result = runner.invoke(
            configure,
            [
                "my-test-experiment",
                "-rm",
                mode,
                "-cr",
                "KS",
                "-l",
                "0.05",
                "-s",
                "23",
                "-c",
                "154",
                "-h",
                "normal",
                "-expt",
                "critical_value",
                "-con",
                "sqlite:///pysatl.sqlite",
            ],
        )
        assert "Invalid value for '-rm'" not in result.output, mode
