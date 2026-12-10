"""Tests for the shared experiment creation defaults."""

import dataclasses

import pytest
from click.testing import CliRunner

from pysatl_experiment.cli.commands.create import create
from pysatl_experiment.cli.validation.schemas.experiment import GenerationOnlyConfig
from pysatl_experiment.configuration.defaults import (
    DEFAULT_EXPERIMENT_SETTINGS,
    DEFAULT_PARALLEL_WORKERS,
    default_experiment_settings,
)
from pysatl_experiment.configuration.experiment_config.generation_only import GenerationOnlyExperimentConfig


EXPECTED_SETTINGS = {
    "generator_type": "standard",
    "executor_type": "standard",
    "report_builder_type": "standard",
    "run_mode": "reuse",
    "report_mode": "with-chart",
    "parallel_workers": 1,
}


def test_shared_settings_hold_the_expected_values() -> None:
    """The shared mapping keeps the values the create command always wrote."""
    assert dict(DEFAULT_EXPERIMENT_SETTINGS) == EXPECTED_SETTINGS


def test_shared_settings_are_read_only() -> None:
    """Callers cannot mutate the authoritative mapping."""
    with pytest.raises(TypeError):
        DEFAULT_EXPERIMENT_SETTINGS["run_mode"] = "rerun"  # type: ignore[index]


def test_default_settings_returns_an_independent_copy() -> None:
    """Each caller gets its own dictionary, so edits do not leak."""
    first = default_experiment_settings()
    first["run_mode"] = "rerun"

    assert default_experiment_settings() == EXPECTED_SETTINGS
    assert dict(DEFAULT_EXPERIMENT_SETTINGS) == EXPECTED_SETTINGS


def test_create_writes_the_shared_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """The create command persists exactly the shared defaults."""
    saved: dict[str, object] = {}

    def fake_save(name: str, data: dict) -> None:
        saved["name"] = name
        saved["data"] = data

    monkeypatch.setattr("pysatl_experiment.cli.commands.create.is_experiment_exists", lambda _name: False)
    monkeypatch.setattr("pysatl_experiment.cli.commands.create.save_experiment_data", fake_save)

    result = CliRunner().invoke(create, ["shared-defaults"])

    assert result.exit_code == 0
    assert saved["data"] == {"name": "shared_defaults", "config": EXPECTED_SETTINGS}


def test_validation_models_reuse_the_parallel_workers_default() -> None:
    """The validation model and the dataclass take the worker count from one place."""
    dataclass_defaults = {field.name: field.default for field in dataclasses.fields(GenerationOnlyExperimentConfig)}

    assert DEFAULT_PARALLEL_WORKERS == EXPECTED_SETTINGS["parallel_workers"]
    assert GenerationOnlyConfig.model_fields["parallel_workers"].default == DEFAULT_PARALLEL_WORKERS
    assert dataclass_defaults["parallel_workers"] == DEFAULT_PARALLEL_WORKERS
