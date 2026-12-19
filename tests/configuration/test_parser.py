"""Tests for typed configuration, path portability, and semantic validation."""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, NoReturn

import pytest
from sqlalchemy.engine import make_url

from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.experiment_config_service import ExperimentConfigService
from pysatl_experiment.service.configuration.time_complexity_config_parser import TimeComplexityConfigParser
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.types.configuration.time_complexity_experiment_config import TimeComplexityExperimentConfig


def parse(document: dict[str, Any], tmp_path: Path) -> TimeComplexityExperimentConfig:
    return ExperimentConfigService(TimeComplexityConfigParser()).parse(
        LoadedConfig(RawConfig(document), tmp_path / "config.yaml")
    )


def test_example_json_and_yaml_produce_identical_typed_configs() -> None:
    folder = Path(__file__).resolve().parents[2] / "experiment_example/configs/time_complexity"
    configs = []
    for extension in ["json", "yaml"]:
        loaded = ConfigLoader().load(folder / f"normal_time_complexity.{extension}")
        configs.append(ExperimentConfigService(TimeComplexityConfigParser()).parse(loaded))
    assert configs[0] == configs[1]
    assert isinstance(configs[0], TimeComplexityExperimentConfig)
    assert configs[0].kind == "time_complexity"
    assert len(configs[0].scenarios[0].criteria) == 10
    assert configs[0].reports[0].template_path.is_file()


def test_relative_paths_follow_source_directory_from_another_cwd(
    document: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "mount"
    folder = workspace / "configs"
    folder.mkdir(parents=True)
    templates = workspace / "templates"
    templates.mkdir()
    template = templates / "custom.html"
    template.write_text("<html/>")
    document["storage_connection"] = "sqlite:///../data/results.sqlite"
    document["reports"] = [{"template_path": "../templates/custom.html", "results_path": "../reports"}]
    path = folder / "timing.json"
    path.write_text(json.dumps(document))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    loaded = ConfigLoader().load(path)
    config = ExperimentConfigService(TimeComplexityConfigParser()).parse(loaded)
    assert config.reports[0].template_path == template
    assert config.reports[0].results_path == workspace / "reports"
    assert make_url(config.storage_connection).database == str(workspace / "data/results.sqlite")
    assert not (workspace / "reports").exists()
    assert not (workspace / "data").exists()
    assert loaded.raw.to_dict() == document


@pytest.mark.parametrize(
    "connection", ["sqlite://", "sqlite:///:memory:", "postgresql://user:secret@db:5432/experiments"]
)
def test_memory_and_server_urls_remain_unchanged(document: dict[str, Any], tmp_path: Path, connection: str) -> None:
    document["storage_connection"] = connection
    assert parse(document, tmp_path).storage_connection == connection


def test_absolute_paths_are_preserved_and_multiple_templates_supported(
    document: dict[str, Any], tmp_path: Path
) -> None:
    template = tmp_path / "custom.html"
    template.write_text("<html/>")
    document["reports"].append({"template_path": str(template), "results_path": str(tmp_path / "output")})
    config = parse(document, tmp_path)
    assert len(config.reports) == 2
    assert config.reports[1].template_path == template
    assert config.reports[1].results_path == tmp_path / "output"


@pytest.mark.parametrize(
    "path,value",
    [
        (("generate", "samples_count"), True),
        (("generate", "samples_count"), "30"),
        (("generate", "sample_sizes"), [0]),
        (("generate", "sample_sizes"), [32, 32]),
        (("generate", "seed"), -1),
        (("execute", "read_batch_size"), 0),
        (("execute", "measurement", "repeats_per_sample"), 0),
        (("execute", "measurement", "process_runs"), False),
        (("execute", "measurement", "timer"), "time"),
        (("execute", "measurement", "mode"), "unknown"),
        (("scenarios", 0, "distribution", "distribution_params", "var"), float("inf")),
        (("scenarios", 0, "criteria"), []),
        (("experiment_type",), "power"),
        (("unexpected",), 1),
    ],
)
def test_invalid_values_include_structured_paths(
    document: dict[str, Any], tmp_path: Path, path: tuple[str | int, ...], value: str | float | int | list[int]
) -> None:
    target: Any = document
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ConfigValidationError) as error:
        parse(document, tmp_path)
    assert error.value.source_path == tmp_path / "config.yaml"
    assert any(issue.path[: len(path)] == path for issue in error.value.issues)


@pytest.mark.parametrize(
    "report",
    [
        {"template": "tc_template", "template_path": "custom.html", "results_path": "reports"},
        {"results_path": "reports"},
        {"template": "../tc_template", "results_path": "reports"},
        {"template": "unknown", "results_path": "reports"},
        {"template_path": "absent.html", "results_path": "reports"},
        {"template": "tc_template", "results_path": ""},
        {"template": "tc_template", "results_path": None},
    ],
)
def test_invalid_report_selectors_and_paths(
    document: dict[str, Any], tmp_path: Path, report: dict[str, str | None]
) -> None:
    document["reports"] = [report]
    with pytest.raises(ConfigValidationError) as error:
        parse(document, tmp_path)
    assert error.value.issues[0].path[:2] == ("reports", 0)


def test_duplicate_scenario_names_are_rejected(document: dict[str, Any], tmp_path: Path) -> None:
    document["scenarios"].append(deepcopy(document["scenarios"][0]))
    with pytest.raises(ConfigValidationError, match="unique"):
        parse(document, tmp_path)


def test_abstract_config_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        AbstractExperimentConfig(experiment_name="name", experiment_type="custom")  # type: ignore[abstract]


def test_loaded_config_requires_absolute_source() -> None:
    with pytest.raises(ValueError, match="absolute"):
        LoadedConfig(RawConfig({}), Path("relative.yaml"))


@pytest.mark.parametrize(
    "mode,target,valid", [("single_call", None, True), ("single_call", 100, False), ("calibrated_loop", None, False)]
)
def test_measurement_mode_and_calibration_are_consistent(
    document: dict[str, Any], tmp_path: Path, mode: str, target: int | None, valid: bool
) -> None:
    document["execute"]["measurement"]["mode"] = mode
    document["execute"]["measurement"]["target_block_duration_ms"] = target
    if valid:
        assert parse(document, tmp_path).execute.measurement.mode == mode
    else:
        with pytest.raises(ConfigValidationError, match="target_block_duration_ms"):
            parse(document, tmp_path)


@pytest.mark.parametrize("connection", ["not a URL", "sqlite://server/database", "sqlite:///file:data?uri=true"])
def test_invalid_database_urls_are_reported_without_connecting(
    document: dict[str, Any], tmp_path: Path, connection: str
) -> None:
    document["storage_connection"] = connection
    with pytest.raises(ConfigValidationError) as error:
        parse(document, tmp_path)
    assert error.value.issues[0].path == ("storage_connection",)


def test_existing_file_cannot_be_used_as_output_directory(document: dict[str, Any], tmp_path: Path) -> None:
    output = tmp_path / "file"
    output.write_text("existing")
    document["reports"][0]["results_path"] = str(output)
    with pytest.raises(ConfigValidationError, match="directory"):
        parse(document, tmp_path)


def test_duplicate_criterion_configuration_is_rejected(document: dict[str, Any], tmp_path: Path) -> None:
    document["scenarios"][0]["criteria"].append(deepcopy(document["scenarios"][0]["criteria"][0]))
    with pytest.raises(ConfigValidationError, match="unique"):
        parse(document, tmp_path)


def test_config_data_can_be_serialized_and_revalidated(document: dict[str, Any], tmp_path: Path) -> None:
    config = parse(document, tmp_path)
    assert TimeComplexityExperimentConfig.model_validate_json(config.model_dump_json()) == config


def test_internal_report_model_rejects_unresolved_paths() -> None:
    from pydantic import ValidationError

    from pysatl_experiment.types.configuration import ReportConfig

    with pytest.raises(ValidationError, match="absolute"):
        ReportConfig(template_path=Path("relative.html"), results_path=Path("/output"))


def test_config_service_loads_file_with_source_relative_paths(document: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(document))
    config = ExperimentConfigService(TimeComplexityConfigParser()).load(path)
    assert isinstance(config, TimeComplexityExperimentConfig)
    assert config.reports[0].template_path.is_absolute()
    assert config.reports[0].results_path == (tmp_path / document["reports"][0]["results_path"]).resolve()


def test_direct_parser_has_no_source_or_file_access(document: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    document["reports"] = []

    def forbidden(self: Path, strict: bool = False) -> NoReturn:
        pytest.fail("A configuration parser must not access the filesystem")

    monkeypatch.setattr(Path, "resolve", forbidden)
    monkeypatch.setattr(Path, "is_file", forbidden)
    config = TimeComplexityConfigParser().parse(RawConfig(document))
    assert config.experiment_name == document["experiment_name"]


def test_direct_parser_reports_validation_errors_without_source(document: dict[str, Any]) -> None:
    document["reports"] = []
    document["generate"]["samples_count"] = 0
    with pytest.raises(ConfigValidationError) as error:
        TimeComplexityConfigParser().parse(RawConfig(document))
    assert error.value.source_path is None
    assert error.value.issues[0].path == ("generate", "samples_count")
