"""Read complete power curves and reject stale or incompatible sources."""

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.persistence import AbstractPowerExecutionResultDAO
from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.models import (
    ExperimentExecution,
    PowerCalibration,
    PowerExecutionResult,
    PowerResult,
)
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value import CalibrationIdentity
from pysatl_experiment.types.efficiency import EfficiencyCurve
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.power.power_series import PowerSeries


def _execution(execution_id: int = 7) -> ExperimentExecution:
    started = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return ExperimentExecution(
        execution_id,
        "power",
        "power",
        Path(__file__).resolve(),
        "{}",
        started,
        status="succeeded",
        finished_at=started,
    )


def _series(size: int) -> PowerSeries:
    generator = ResolvedGeneratorSpec("test", "normal", "normal", "1", (("mean", 0.0), ("var", 1.0)))
    criterion = ResolvedCriterionSpec("test", "normal", "SW", "SW-impl", "1", "{}")
    calibration = CalibrationIdentity("SW", (), "{}", size, "left")
    samples = GeneratedSampleQuery(
        experiment_name="power",
        series_id="series",
        sample_size=size,
        sample_index_start=0,
        sample_index_stop=10,
    )
    return PowerSeries("shift", samples, criterion, calibration, generator, generator)


def _binding(size: int) -> PowerExecutionResult:
    return PowerExecutionResult(7, _series(size), Decimal("0.05"), "calibration", f"r{size}")


def _calibration(size: int) -> PowerCalibration:
    return PowerCalibration(CalibrationIdentity("SW", (), "{}", size, "left"), Decimal("0.05"), 100, 1.0, None)


def test_source_requires_latest_successful_power_execution() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    results = create_autospec(PowerResultReader, instance=True)
    reader = PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True))
    successful = _execution()
    history.latest.return_value = successful
    assert reader.source("power") == successful
    history.latest.assert_called_once_with("power", successful_only=True)

    invalid = (
        None,
        replace(successful, experiment_type="critical_value"),
        replace(successful, status="running", finished_at=None),
        replace(successful, status="failed", error="boom"),
    )
    for execution in invalid:
        history.latest.return_value = execution
        with pytest.raises(ValueError, match="successful execution"):
            reader.source("power")


def test_read_returns_compact_points_and_checks_execution_around_read() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    history.latest.return_value = _execution()
    results = create_autospec(PowerResultReader, instance=True)
    results.read_result.side_effect = [
        (_calibration(8), PowerResult("power", "r8", 10, 3)),
        (_calibration(12), PowerResult("power", "r12", 10, 7)),
    ]
    curve = EfficiencyCurve("result", 7, Decimal("0.05"), (_binding(8), _binding(12)))

    points = PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True)).read(
        curve
    )

    assert [(point.sample_size, point.result_id, point.samples_count, point.rejected_count) for point in points] == [
        (8, "r8", 10, 3),
        (12, "r12", 10, 7),
    ]
    assert [call.args[1] for call in results.read_result.call_args_list] == [Decimal("0.05"), Decimal("0.05")]
    assert history.latest.call_count == 2


def test_read_rejects_source_execution_changed_during_or_before_read() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    results = create_autospec(PowerResultReader, instance=True)
    curve = EfficiencyCurve("result", 7, Decimal("0.05"), (_binding(8),))

    history.latest.side_effect = [_execution(7), _execution(8)]
    results.read_result.return_value = (_calibration(8), PowerResult("power", "r8", 10, 3))
    with pytest.raises(ValueError, match="changed during efficiency calculation"):
        PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True)).read(curve)

    history.latest.side_effect = None
    history.latest.return_value = _execution(8)
    with pytest.raises(ValueError, match="changed during efficiency calculation"):
        PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True)).read(curve)


def test_read_propagates_missing_power_results() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    history.latest.return_value = _execution()
    results = create_autospec(PowerResultReader, instance=True)
    results.read_result.side_effect = ValueError("Missing saved power result for shift/SW, n=8, alpha=0.05")
    curve = EfficiencyCurve("result", 7, Decimal("0.05"), (_binding(8),))
    with pytest.raises(ValueError, match="Missing saved power result"):
        PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True)).read(curve)


def test_unbound_execution_requires_new_power_run() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    results = create_autospec(PowerResultReader, instance=True)
    bindings = create_autospec(AbstractPowerExecutionResultDAO, instance=True)
    bindings.iterate.return_value = iter(())
    reader = PowerCurveReader(history, results, bindings)
    with pytest.raises(ValueError, match="Run power again with reuse or overwrite"):
        reader.bindings(_execution(), "shift", Decimal("0.05"))
    results.read_result.assert_not_called()


def test_mismatched_execution_cannot_supply_a_point() -> None:
    history = create_autospec(AbstractExperimentExecutionReader, instance=True)
    history.latest.return_value = _execution()
    results = create_autospec(PowerResultReader, instance=True)
    reader = PowerCurveReader(history, results, create_autospec(AbstractPowerExecutionResultDAO, instance=True))
    curve = EfficiencyCurve("result", 7, Decimal("0.05"), (replace(_binding(8), execution_id=6),))
    with pytest.raises(ValueError, match="does not match the selected execution"):
        reader.read(curve)
    results.read_result.assert_not_called()
