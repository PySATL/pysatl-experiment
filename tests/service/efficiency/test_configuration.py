"""Validate efficiency configuration invariants and strategy selection."""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from pysatl_experiment.exception import ConfigValidationError
from pysatl_experiment.service.configuration import EfficiencyConfigParser
from pysatl_experiment.types.configuration import EfficiencyExperimentConfig, RawConfig


def _power_document() -> dict[str, Any]:
    return {
        "experiment_name": "efficiency",
        "storage_connection": "sqlite:///:memory:",
        "scenario": "shift",
        "power_experiment": "power",
        "significance_levels": ["0.05"],
    }


def test_parser_accepts_registered_strategy_and_serializes_snapshot() -> None:
    parser = EfficiencyConfigParser({("hl", "numeric")})

    config = parser.parse(RawConfig(_power_document()))

    assert (config.measure, config.method, config.min_power, config.run_mode) == ("hl", "numeric", 0.4, "reuse")
    assert config.significance_levels == [Decimal("0.05")]
    assert not {"seed", "sample_sizes", "samples_count"} & config.model_dump().keys()
    assert EfficiencyExperimentConfig.model_validate_json(config.model_dump_json()) == config


def test_parser_reports_unsupported_strategy_and_validation_paths() -> None:
    parser = EfficiencyConfigParser({("hl", "numeric")})

    unknown_strategy = _power_document()
    unknown_strategy["method"] = "bootstrap"
    with pytest.raises(ConfigValidationError) as error:
        parser.parse(RawConfig(unknown_strategy))
    assert error.value.issues[0].path == ("method",)
    assert error.value.issues[0].code == "unsupported_strategy"
    assert "hl/bootstrap" in error.value.issues[0].message

    invalid = _power_document()
    invalid["min_power"] = 1.0
    with pytest.raises(ConfigValidationError) as validation:
        parser.parse(RawConfig(invalid))
    assert any(issue.path[:1] == ("min_power",) for issue in validation.value.issues)


@pytest.mark.parametrize(
    "document",
    [
        {**_power_document(), "power_experiment": None},
        {**_power_document(), "power_experiment": "efficiency"},
        {
            **_power_document(),
            "scenario": {
                "name": "shift",
                "hypothesis": {"distribution_type": "normal", "distribution_params": {"mean": 0, "var": 1}},
                "distribution": {"distribution_type": "normal", "distribution_params": {"mean": 1, "var": 1}},
                "criteria": [{"criterion_code": "SW"}],
            },
        },
        {**_power_document(), "sample_sizes": [10, 20, 30, 40, 50]},
        {**_power_document(), "significance_levels": ["0.05", "0.05"]},
        {**_power_document(), "significance_levels": ["1"]},
        {**_power_document(), "min_power": 1.0},
        {**_power_document(), "unknown": True},
    ],
)
def test_invalid_source_selection_and_unused_fields_are_rejected(document: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        EfficiencyExperimentConfig.model_validate(document)
