"""Register efficiency strategies, owned tables, and configuration parsing."""

import pytest

from pysatl_experiment.exception import ConfigValidationError
from pysatl_experiment.factory.provider import EfficiencyExperimentProvider
from pysatl_experiment.service.efficiency import HodgesLehmannEstimator
from pysatl_experiment.types.configuration import EfficiencyExperimentConfig, RawConfig


def _power_document() -> dict[str, object]:
    return {
        "experiment_name": "efficiency",
        "storage_connection": "sqlite:///:memory:",
        "scenario": "shift",
        "power_experiment": "power",
        "significance_levels": ["0.05"],
    }


def test_provider_metadata_strategies_and_owned_tables() -> None:
    provider = EfficiencyExperimentProvider()
    assert provider.kind == "efficiency"
    strategies = provider.strategies()
    assert set(strategies) == {("hl", "numeric")}
    assert isinstance(strategies[("hl", "numeric")](), HodgesLehmannEstimator)
    assert "efficiency_result" in {table.name for table in provider.owned_tables()}


def test_provider_parser_accepts_registered_strategy_and_rejects_unknown() -> None:
    provider = EfficiencyExperimentProvider()
    parser = provider.create_config_parser()
    config = parser.parse(RawConfig(_power_document()))
    assert config == EfficiencyExperimentConfig.model_validate(_power_document())
    assert provider.storage_connection(config) == "sqlite:///:memory:"

    invalid = _power_document()
    invalid["method"] = "unknown"
    with pytest.raises(ConfigValidationError, match="Unsupported hl/unknown"):
        parser.parse(RawConfig(invalid))
