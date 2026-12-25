"""Verify calculation checkpoints, reuse, and analytic references."""

import math
from collections.abc import Mapping
from decimal import Decimal

import pytest
from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.abstract_analytic_exponent import AbstractAnalyticExponent
from pysatl_experiment.service.efficiency.efficiency_calculation_step import EfficiencyCalculationStep
from pysatl_experiment.service.efficiency.hodges_lehmann_estimator import HodgesLehmannEstimator
from pysatl_experiment.service.efficiency.normal_location_scale_exponent import NormalLocationScaleExponent
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.efficiency.power_point import PowerPoint
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask


class _FakeCurveReader(PowerCurveReader):
    def __init__(self, points: tuple[PowerPoint, ...]) -> None:
        self._points = points
        self.reads = 0

    @override
    def read(self, curve: EfficiencyCurve) -> tuple[PowerPoint, ...]:
        self.reads += 1
        return self._points


class _RecordingDAO(AbstractEfficiencyResultDAO):
    def __init__(self, existing: Mapping[tuple[str, str], EfficiencyEstimate] | None = None) -> None:
        self.saved: dict[str, EfficiencyEstimate] = {}
        self.sources: list[int] = []
        self._existing = dict(existing or {})

    @override
    def read(self, experiment_name: str, result_id: str) -> EfficiencyEstimate | None:
        return self._existing.get((experiment_name, result_id))

    @override
    def write_batch(
        self,
        experiment_name: str,
        source_execution_id: int,
        estimates: Mapping[str, EfficiencyEstimate | BahadurEstimate],
    ) -> None:
        self.sources.append(source_execution_id)
        for result_id, estimate in estimates.items():
            assert isinstance(estimate, EfficiencyEstimate)
            self.saved[result_id] = estimate

    @override
    def delete(self, experiment_name: str) -> None:
        self.saved.clear()


class _FixedAnalytic(AbstractAnalyticExponent):
    def __init__(self, supported: bool, value: float) -> None:
        self._supported = supported
        self._value = value

    @override
    def supports(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> bool:
        return self._supported

    @override
    def exponent(self, hypothesis: DistributionConfig, alternative: DistributionConfig) -> float:
        return self._value


def _task(hypothesis: DistributionConfig, distribution: DistributionConfig) -> EfficiencyTask:
    curve = EfficiencyCurve("rid", 1, Decimal("0.05"), ())
    return EfficiencyTask("exp", curve, ("hl", "numeric"), 0.4, hypothesis, distribution)


def _points() -> tuple[PowerPoint, ...]:
    return (
        PowerPoint(10, "a", 100, 50),
        PowerPoint(20, "b", 200, 150),
        PowerPoint(30, "c", 40, 35),
    )


def _normal(mean: float, var: float) -> DistributionConfig:
    return DistributionConfig(distribution_type="normal", distribution_params={"mean": mean, "var": var})


def test_step_attaches_analytic_exponent_for_supported_pair() -> None:
    results = _RecordingDAO()
    source = _FakeCurveReader(_points())
    step = EfficiencyCalculationStep(
        source,
        results,
        {("hl", "numeric"): HodgesLehmannEstimator()},
        (NormalLocationScaleExponent(),),
    )
    task = _task(_normal(0.0, 1.0), _normal(0.0, 4.0))

    step.execute(task)

    estimate = results.saved["rid"]
    assert estimate.analytic == pytest.approx(0.5 * (math.log(4.0) - 0.75))
    assert estimate.points == _points()
    assert results.sources == [1]
    assert source.reads == 1


def test_step_leaves_analytic_none_for_unsupported_pair() -> None:
    results = _RecordingDAO()
    step = EfficiencyCalculationStep(
        _FakeCurveReader(_points()),
        results,
        {("hl", "numeric"): HodgesLehmannEstimator()},
        (NormalLocationScaleExponent(),),
    )
    unsupported = DistributionConfig(distribution_type="exponential", distribution_params={"rate": 1.0})

    step.execute(_task(unsupported, unsupported))

    assert results.saved["rid"].analytic is None


def test_overflow_preserves_numeric_fit_and_logs_reason(caplog: pytest.LogCaptureFixture) -> None:
    results = _RecordingDAO()
    estimator = HodgesLehmannEstimator()
    step = EfficiencyCalculationStep(
        _FakeCurveReader(_points()), results, {("hl", "numeric"): estimator}, (NormalLocationScaleExponent(),)
    )
    task = _task(_normal(0.0, 1e308), _normal(0.0, 0.1))
    step.execute(task)
    assert results.saved["rid"] == estimator.estimate(_points(), task.min_power)
    assert "KL divergence" in caplog.text


def test_step_uses_first_supporting_analytic_provider() -> None:
    results = _RecordingDAO()
    step = EfficiencyCalculationStep(
        _FakeCurveReader(_points()),
        results,
        {("hl", "numeric"): HodgesLehmannEstimator()},
        (_FixedAnalytic(False, 99.0), _FixedAnalytic(True, 1.25), _FixedAnalytic(True, 5.0)),
    )
    step.execute(_task(_normal(0.0, 1.0), _normal(1.0, 1.0)))
    assert results.saved["rid"].analytic == 1.25


def test_step_reuses_saved_estimate_without_touching_source_or_storage() -> None:
    existing = EfficiencyEstimate(1.0, 0.1, (0.9, 1.1), _points())
    results = _RecordingDAO({("exp", "rid"): existing})
    source = _FakeCurveReader(_points())
    step = EfficiencyCalculationStep(source, results, {("hl", "numeric"): HodgesLehmannEstimator()})

    step.execute(_task(_normal(0.0, 1.0), _normal(1.0, 1.0)))

    assert source.reads == 0
    assert results.sources == []
    assert results.saved == {}
