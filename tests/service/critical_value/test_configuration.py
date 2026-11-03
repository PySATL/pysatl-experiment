"""Critical-value validation remains independent of storage and library discovery."""

from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import JsonValue, ValidationError

from pysatl_experiment.exception import ConfigValidationError
from pysatl_experiment.service.configuration import CriticalValueConfigParser, ExperimentConfigService
from pysatl_experiment.types.configuration import CriticalValueExecutionConfig, CriticalValueExperimentConfig, RawConfig


def test_new_json_and_yaml_examples_have_the_same_configuration() -> None:
    directory = Path(__file__).resolve().parents[3] / "experiment_example/configs/critical_values"
    service = ExperimentConfigService(CriticalValueConfigParser())
    assert service.load(directory / "normal_critical_value.yaml") == service.load(
        directory / "normal_critical_value.json"
    )


@pytest.mark.parametrize("levels", [[0], [1], [0.05, 0.05], [0.00000000001], [float("nan")]])
def test_invalid_levels_are_rejected(levels: list[float]) -> None:
    with pytest.raises(ValidationError):
        CriticalValueExecutionConfig.model_validate({"significance_levels": levels})


def test_parser_does_not_resolve_criterion_and_enforces_publication_limit() -> None:
    execution: dict[str, JsonValue] = {"significance_levels": [0.05], "catalog_max_statistics": 5}
    raw = {
        "experiment_type": "critical_value",
        "experiment_name": "test",
        "run_mode": "reuse",
        "storage_connection": "sqlite:///:memory:",
        "generate": {"seed": 42, "samples_count": 10, "sample_sizes": [8]},
        "scenarios": [
            {
                "name": "normal",
                "distribution": {"distribution_type": "normal"},
                "criteria": [{"criterion_code": "CUSTOM"}],
            }
        ],
        "execute": execution,
    }
    with patch(
        "pysatl_experiment.factory.criterion.pysatl_criterion_factory.PysatlCriterionFactory.resolve",
        side_effect=AssertionError("Parser must not resolve library criteria"),
    ):
        with pytest.raises(ConfigValidationError):
            CriticalValueConfigParser().parse(RawConfig(raw))
        execution["catalog_max_statistics"] = 10
        parsed = CriticalValueConfigParser().parse(RawConfig(raw))
        assert parsed.scenarios[0].criteria[0].criterion_code == "CUSTOM"


def test_cross_family_calibration_is_rejected() -> None:
    with pytest.raises(ValidationError, match="null hypothesis family"):
        CriticalValueExperimentConfig.model_validate(
            {
                "experiment_name": "test",
                "run_mode": "reuse",
                "storage_connection": "sqlite:///:memory:",
                "generate": {"seed": 42, "samples_count": 10, "sample_sizes": [8]},
                "scenarios": [
                    {
                        "name": "alternative",
                        "hypothesis": "normal",
                        "distribution": {"distribution_type": "laplace"},
                        "criteria": [{"criterion_code": "SW"}],
                    }
                ],
                "execute": {"significance_levels": [0.05]},
            }
        )
