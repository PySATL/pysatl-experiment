"""Tests for stable, versioned identities and conservative reuse boundaries."""

import pytest

from pysatl_experiment.service.planning import ConfigurationTimeComplexityIdentityService
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.planning import TimeComplexityStepIds


@pytest.fixture
def identities() -> ConfigurationTimeComplexityIdentityService:
    return ConfigurationTimeComplexityIdentityService(
        generator_revision="test", criterion_revision="test", measurement_environment="test"
    )


def test_parameter_mapping_order_does_not_change_identity(
    identities: ConfigurationTimeComplexityIdentityService,
) -> None:
    first = CriterionConfig(criterion_code="custom", parameters={"a": 1, "nested": {"b": True, "c": "value"}})
    second = CriterionConfig(criterion_code="custom", parameters={"nested": {"c": "value", "b": True}, "a": 1})
    assert identities.create_criterion_id("normal", first) == identities.create_criterion_id("normal", second)


def test_seed_hypothesis_and_criterion_parameters_affect_identities(
    identities: ConfigurationTimeComplexityIdentityService,
) -> None:
    distribution = DistributionConfig(distribution_type="normal")
    assert identities.create_series_id(distribution, 42) != identities.create_series_id(distribution, 43)
    first = CriterionConfig(criterion_code="custom", parameters={"flag": True})
    second = CriterionConfig(criterion_code="custom", parameters={"flag": False})
    assert identities.create_criterion_id("normal", first) != identities.create_criterion_id("normal", second)
    assert identities.create_criterion_id("normal", first) != identities.create_criterion_id("laplace", first)


def test_implementation_revisions_and_environment_prevent_incompatible_reuse() -> None:
    original = ConfigurationTimeComplexityIdentityService(
        generator_revision="gen-v1", criterion_revision="crit-v1", measurement_environment="host-v1"
    )
    revised = ConfigurationTimeComplexityIdentityService(
        generator_revision="gen-v2", criterion_revision="crit-v2", measurement_environment="host-v2"
    )
    distribution = DistributionConfig(distribution_type="normal")
    criterion = CriterionConfig(criterion_code="SW")
    measurement = MeasurementConfig(mode="single_call")
    assert original.create_series_id(distribution, 42) != revised.create_series_id(distribution, 42)
    assert original.create_criterion_id("normal", criterion) != revised.create_criterion_id("normal", criterion)
    assert original.create_measurement_id(measurement) != revised.create_measurement_id(measurement)


@pytest.mark.parametrize("revision", ["", " "])
def test_empty_revisions_are_rejected(revision: str) -> None:
    with pytest.raises(ValueError, match="nonempty"):
        ConfigurationTimeComplexityIdentityService(
            generator_revision=revision, criterion_revision="criteria", measurement_environment="host"
        )


@pytest.mark.parametrize("ids", [TimeComplexityStepIds()])
def test_custom_step_identifiers_must_remain_distinct(ids: TimeComplexityStepIds) -> None:
    with pytest.raises(ValueError, match="distinct"):
        TimeComplexityStepIds(generation=ids.measurement)
