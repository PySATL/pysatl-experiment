"""Verify efficiency planning, ordering, source validation, and report attachment."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from pysatl_experiment.persistence.models import ExperimentExecution, PowerExecutionResult
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.service.planning.bahadur_experiment_planner import BahadurExperimentPlanner
from pysatl_experiment.service.planning.efficiency_experiment_planner import EfficiencyExperimentPlanner
from pysatl_experiment.types.configuration import EfficiencyExperimentConfig, PowerExperimentConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value import CalibrationIdentity
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning import EfficiencyReportTask, EfficiencyTask
from pysatl_experiment.types.power.power_series import PowerSeries


def _generator(kind: str, mean: float) -> ResolvedGeneratorSpec:
    return ResolvedGeneratorSpec("test", kind, f"{kind}-impl", "1", (("mean", mean), ("var", 1.0)))


def _criterion(code: str) -> ResolvedCriterionSpec:
    return ResolvedCriterionSpec("test", "normal", code, f"{code}-impl", "1", "{}")


def _series(
    criterion: ResolvedCriterionSpec, size: int, *, scenario: str = "shift", alternative: ResolvedGeneratorSpec
) -> PowerSeries:
    samples = GeneratedSampleQuery(
        experiment_name="power",
        series_id="series",
        sample_size=size,
        sample_index_start=0,
        sample_index_stop=10,
    )
    calibration = CalibrationIdentity(criterion.criterion_code, (), "{}", size, "left")
    return PowerSeries(scenario, samples, criterion, calibration, _generator("normal", 0.0), alternative)


def _execution(config: PowerExperimentConfig, path: Path) -> ExperimentExecution:
    started = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return ExperimentExecution(
        7,
        config.experiment_name,
        "power",
        path,
        config.model_dump_json(),
        started,
        status="succeeded",
        finished_at=started,
    )


def _power_config() -> PowerExperimentConfig:
    return PowerExperimentConfig.model_validate(
        {
            "experiment_name": "power",
            "run_mode": "reuse",
            "storage_connection": "sqlite:///:memory:",
            "generate": {"seed": 42, "samples_count": 10, "sample_sizes": [8, 12]},
            "scenarios": [
                {
                    "name": "shift",
                    "hypothesis": {"distribution_type": "normal", "distribution_params": {"mean": 0, "var": 1}},
                    "distribution": {"distribution_type": "normal", "distribution_params": {"mean": 1, "var": 1}},
                    "criteria": [{"criterion_code": "SW"}, {"criterion_code": "KS"}],
                }
            ],
            "execute": {"significance_levels": ["0.05", "0.1"], "calibration_min_samples": 10},
        }
    )


def _efficiency_config(tmp_path: Path) -> EfficiencyExperimentConfig:
    template = tmp_path / "report.html"
    template.write_text("{{ report_name }}", encoding="utf-8")
    return EfficiencyExperimentConfig.model_validate(
        {
            "experiment_name": "efficiency",
            "run_mode": "reuse",
            "storage_connection": "sqlite:///:memory:",
            "power_experiment": "power",
            "scenario": "shift",
            "significance_levels": ["0.05", "0.1"],
            "min_power": 0.3,
            "reports": [
                {
                    "template_path": template,
                    "results_path": tmp_path / "reports",
                    "report_mode": "without-chart",
                    "output_format": "html",
                }
            ],
        }
    )


def _planner(
    tmp_path: Path,
) -> tuple[EfficiencyExperimentPlanner, PowerExperimentConfig, MagicMock]:
    source: MagicMock = create_autospec(PowerCurveReader, instance=True)
    power = _power_config()
    source.source.return_value = _execution(power, tmp_path / "power.json")
    source.read.return_value = ()
    alt = _generator("normal", 1.0)
    sw, ks = _criterion("SW"), _criterion("KS")
    # Deliberately provide sizes out of order; the planner must sort the curve.
    series = (
        _series(sw, 12, alternative=alt),
        _series(sw, 8, alternative=alt),
        _series(ks, 8, alternative=alt),
        _series(ks, 12, alternative=alt),
    )
    source.bindings.side_effect = [
        tuple(PowerExecutionResult(7, item, alpha, "calibration", "result") for item in series)
        for alpha in power.execute.significance_levels
    ]
    bahadur: MagicMock = create_autospec(BahadurExperimentPlanner, instance=True)
    return EfficiencyExperimentPlanner(source, bahadur), power, source


def test_power_curve_plan_groups_by_criterion_orders_sizes_and_attaches_reports(tmp_path: Path) -> None:
    planner, _, source = _planner(tmp_path)
    config = _efficiency_config(tmp_path)
    plan = planner.plan(config)

    efficiency_items = [item for item in plan.items if item.step_id == "calculate_efficiency"]
    report_items = [item for item in plan.items if item.step_id == "report"]
    assert len(efficiency_items) == 4
    assert len(report_items) == 1
    assert [item.step_id for item in plan.items] == ["calculate_efficiency"] * 4 + ["report"]

    tasks: list[EfficiencyTask] = []
    for item in efficiency_items:
        assert isinstance(item.task, EfficiencyTask)
        tasks.append(item.task)
    assert {(task.curve.series[0].criterion_spec.criterion_code, task.curve.alpha) for task in tasks} == {
        ("SW", Decimal("0.05")),
        ("SW", Decimal("0.1")),
        ("KS", Decimal("0.05")),
        ("KS", Decimal("0.1")),
    }
    for task in tasks:
        assert task.experiment_name == "efficiency"
        assert task.strategy == ("hl", "numeric")
        assert task.min_power == 0.3
        assert task.hypothesis.distribution_params["mean"] == 0
        assert task.distribution.distribution_params["mean"] == 1
        assert task.curve.source_execution_id == 7
        assert [series.calibration.sample_size for series in task.curve.series] == [8, 12]
        assert {series.criterion_spec.criterion_id for series in task.curve.series} == {
            task.curve.series[0].criterion_spec.criterion_id
        }
        assert task.curve.series[0].scenario_name == "shift"
    assert len({task.curve.result_id for task in tasks}) == 4
    assert [call.args[0] for call in source.read.call_args_list] == [task.curve for task in tasks]

    report = report_items[0].task
    assert isinstance(report, EfficiencyReportTask)
    assert report.experiment_name == "efficiency"
    assert report.report == config.reports[0]
    assert report.estimates == tuple(tasks)


@pytest.mark.parametrize("missing", [1, 2])
def test_incomplete_execution_fails_before_any_estimate(tmp_path: Path, missing: int) -> None:
    planner, _, source = _planner(tmp_path)
    config = _efficiency_config(tmp_path)
    source.bindings.return_value = next(source.bindings.side_effect)[:-missing]
    source.bindings.side_effect = None
    with pytest.raises(ValueError, match="Incomplete power execution bindings"):
        planner.plan(config)
    source.read.assert_not_called()
