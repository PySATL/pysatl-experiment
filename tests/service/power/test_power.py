"""Power decisions, durable snapshots, quality limits, and binomial uncertainty."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from pysatl_experiment.persistence.models import PowerCalibration, PowerResult
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyPowerResultDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.service.power import PowerCalculationStep
from pysatl_experiment.types.configuration import PowerExecutionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value import AlternativeDirection, CalibrationIdentity
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.power.power_series import PowerSeries


def calibration(tail: AlternativeDirection = "left") -> PowerCalibration:
    return PowerCalibration(
        CalibrationIdentity("criterion", (), "{}", 8, tail),
        Decimal("0.05"),
        100,
        1.0 if tail in ("left", "two_tailed") else None,
        3.0 if tail in ("right", "two_tailed") else None,
    )


@pytest.mark.parametrize(
    ("tail", "value", "expected"),
    [
        ("left", 0.0, True),
        ("left", 1.0, False),
        ("left", 2.0, False),
        ("right", 4.0, True),
        ("right", 3.0, False),
        ("right", 2.0, False),
        ("two_tailed", 0.0, True),
        ("two_tailed", 4.0, True),
        ("two_tailed", 1.0, False),
        ("two_tailed", 3.0, False),
        ("two_tailed", 2.0, False),
    ],
)
def test_decisions_respect_tail_and_accept_boundary(tail: AlternativeDirection, value: float, expected: bool) -> None:
    assert PowerCalculationStep.rejects(value, calibration(tail)) is expected


@pytest.mark.parametrize(
    ("rejected", "expected"),
    [(0, (0.0, 0.2775327998628892)), (5, (0.236593090512564, 0.7634069094874361)), (10, (0.7224672001371107, 1.0))],
)
def test_wilson_matches_reference_values(rejected: int, expected: tuple[float, float]) -> None:
    assert PowerCalculationStep.wilson(rejected, 10) == pytest.approx(expected)


@pytest.mark.parametrize("levels", [[0], [1], [0.05, 0.05], [float("nan")], [0.00000000001]])
def test_significance_level_validation(levels: list[float]) -> None:
    with pytest.raises(ValidationError):
        PowerExecutionConfig.model_validate({"significance_levels": levels})


def test_snapshot_and_result_batches_are_atomic_and_scoped(tmp_path: Path) -> None:
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'power.sqlite'}")
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        dao = SQLAlchemyPowerResultDAO(sessions)
        original = calibration()
        dao.write_calibrations("power", [original, original])
        dao.write_calibrations("foreign", [original])
        other = replace(original, significance_level=Decimal("0.1"))
        with pytest.raises(ValueError, match="Conflicting"):
            dao.write_calibrations("power", [other, replace(original, source_count=200)])
        assert dao.read_calibration("power", other.calibration_id) is None
        assert dao.read_calibration("power", original.calibration_id) == original
        first = PowerResult("power", "first", 10, 3)
        dao.write_batch([first, first])
        with pytest.raises(ValueError, match="Conflicting"):
            dao.write_batch([PowerResult("power", "second", 10, 0), replace(first, rejected_count=4)])
        assert dao.read("power", "second") is None
        assert dao.read("power", "first") == first
        dao.delete("power")
        assert dao.read("power", "first") is None
        assert dao.read_calibration("power", original.calibration_id) is None
        assert dao.read_calibration("foreign", original.calibration_id) == original
    finally:
        sessions.close()


def test_bounded_gap_planning_coalesces_adjacent_windows() -> None:
    from unittest.mock import Mock

    from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
    from pysatl_experiment.persistence.models import DataBatch
    from pysatl_experiment.persistence.queries import GeneratedSampleQuery
    from pysatl_experiment.service.planning import CheckpointRangePlanner

    samples = Mock(spec=AbstractGeneratedSampleDAO)
    samples.read_keys_batch.return_value = DataBatch((), None)
    planner = CheckpointRangePlanner(samples)
    query = GeneratedSampleQuery(
        experiment_name="power", series_id="s", sample_size=8, sample_index_start=0, sample_index_stop=12
    )
    assert list(planner.missing_samples(query, 5, empty=False)) == [query]
    assert samples.read_keys_batch.call_count == 3


def test_new_example_configs_match_and_validate_without_library_resolution() -> None:
    from unittest.mock import patch

    from pysatl_experiment.service.configuration import ExperimentConfigService, PowerConfigParser
    from pysatl_experiment.types.configuration import PowerExperimentConfig, RawConfig

    directory = Path(__file__).resolve().parents[3] / "experiment_example/configs/power"
    service = ExperimentConfigService(PowerConfigParser())
    yaml_config = service.load(directory / "normal_power.yaml")
    assert yaml_config == service.load(directory / "normal_power.json")
    assert isinstance(yaml_config, PowerExperimentConfig)
    assert yaml_config.scenarios[1].hypothesis.distribution_type == "normal"
    assert yaml_config.scenarios[1].distribution.distribution_type == "uniform"
    raw = yaml_config.model_dump(mode="json")
    raw["scenarios"][0]["criteria"] = [{"criterion_code": "CUSTOM"}]
    with patch(
        "pysatl_experiment.factory.criterion.pysatl_criterion_factory.PysatlCriterionFactory.resolve",
        side_effect=AssertionError("Parser must not discover criteria"),
    ):
        assert PowerConfigParser().parse(RawConfig(raw)).scenarios[0].criteria[0].criterion_code == "CUSTOM"
    raw["execute"]["calibration_min_samples"] = raw["execute"]["catalog_max_statistics"] + 1
    with pytest.raises(ValidationError, match="exceeds"):
        PowerExperimentConfig.model_validate(raw)


def test_power_identity_ignores_mapping_order_but_preserves_sequences() -> None:
    """Equivalent inputs share a checkpoint while ordered arguments remain significant."""
    bounds = calibration()
    generator = ResolvedGeneratorSpec("test", "normal", "normal", "1", (("var", 1), ("mean", 0)))
    criterion = ResolvedCriterionSpec("test", "normal", "test", "test", "1", '{"b":[1,2],"a":0}')
    series = PowerSeries(
        "scenario", GeneratedSampleQuery(experiment_name="power"), criterion, bounds.identity, generator, generator
    )
    reordered = replace(
        series,
        criterion_spec=replace(criterion, parameters_json='{"a":0,"b":[1,2]}'),
        alternative_generator=replace(generator, parameters=tuple(reversed(generator.parameters))),
    )
    changed = replace(series, criterion_spec=replace(criterion, parameters_json='{"a":0,"b":[2,1]}'))
    key = PowerResult.key_for(series, bounds)
    assert PowerResult.key_for(reordered, bounds) == key
    assert PowerResult.key_for(changed, bounds) != key
