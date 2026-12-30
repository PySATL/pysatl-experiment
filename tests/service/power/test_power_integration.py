"""Run calibration then power, independently verify decisions, and recover checkpoints."""

import sqlite3
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from pypdf import PdfReader

from pysatl_experiment.factory.provider import CriticalValueExperimentProvider, PowerExperimentProvider
from pysatl_experiment.persistence.models import PowerCalibration, PowerResult
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemyPowerResultDAO,
    SQLAlchemySessionManager,
)
from pysatl_experiment.service import AbstractReportStep
from pysatl_experiment.service.execution import SequentialExperimentExecutor
from pysatl_experiment.service.reporting import ReportArtifactPathResolver
from pysatl_experiment.types.configuration import CriticalValueExperimentConfig, PowerExperimentConfig
from pysatl_experiment.types.planning import GenerationTask, PowerTask


def configurations(tmp_path: Path, workers: int = 1) -> tuple[CriticalValueExperimentConfig, PowerExperimentConfig]:
    connection = f"sqlite:///{tmp_path / 'power.sqlite'}"
    critical = CriticalValueExperimentConfig.model_validate(
        {
            "experiment_name": "null_calibration",
            "storage_connection": connection,
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 30, "sample_sizes": [8, 16], "write_batch_size": 7},
            "scenarios": [
                {
                    "name": "null",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}, {"criterion_code": "AD"}],
                }
            ],
            "execute": {"significance_levels": [0.05]},
        }
    )
    template = Path(__file__).resolve().parents[3] / "resources/report_templates/power_template.html"
    power = PowerExperimentConfig.model_validate(
        {
            "experiment_name": "power",
            "storage_connection": connection,
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 12, "sample_sizes": [8, 16], "write_batch_size": 5},
            "scenarios": [
                {
                    "name": name,
                    "hypothesis": {"distribution_type": "normal"},
                    "distribution": {"distribution_type": family},
                    "criteria": [{"criterion_code": "SW"}, {"criterion_code": "AD"}],
                }
                for name, family in [("null_control", "normal"), ("alternative", "uniform")]
            ],
            "execute": {
                "significance_levels": [0.05, 0.2],
                "calibration_min_samples": 20,
                "catalog_max_statistics": 100,
                "read_batch_size": 5,
                "write_batch_size": 3,
                "parallel_workers": workers,
            },
            "reports": [
                {
                    "template_path": template,
                    "results_path": tmp_path / "reports",
                    "output_format": "pdf",
                    "report_mode": "with-chart",
                }
            ],
        }
    )
    return critical, power


def prepare_calibration(config: CriticalValueExperimentConfig) -> None:
    with CriticalValueExperimentProvider().open(config) as factory:
        SequentialExperimentExecutor().execute(
            factory.create_planner(config).plan(config), factory.create_steps(config)
        )


@pytest.mark.parametrize("workers", [1, 2])
def test_power_counts_pdf_reuse_recovery_and_overwrite(tmp_path: Path, workers: int) -> None:
    critical, power = configurations(tmp_path, workers)
    prepare_calibration(critical)
    executor = SequentialExperimentExecutor()
    with PowerExperimentProvider().open(power) as factory:
        planner = factory.create_planner(power)
        plan = planner.plan(power)
        assert list(dict.fromkeys(item.step_id for item in plan.items)) == [
            "generate",
            "calculate_power",
            "bind_power_results",
            "report",
        ]
        with sqlite3.connect(tmp_path / "power.sqlite") as connection:
            assert connection.execute("select count(*) from power_calibration").fetchone()[0] == 0
            assert connection.execute("select count(*) from critical_values").fetchone()[0] == 4
        steps = factory.create_steps(power, execution_id=101)
        executor.execute(plan, steps)
        with sqlite3.connect(tmp_path / "power.sqlite") as connection:
            pairs = connection.execute(
                """
                SELECT COUNT(*), SUM(c.series_id = p.series_id), SUM(c.sample_payload = p.sample_payload)
                FROM generated_sample c JOIN generated_sample p USING (sample_size, sample_index)
                WHERE c.experiment_name = 'null_calibration' AND p.experiment_name = 'power'
                """
            ).fetchone()
            assert pairs == (48, 0, 0)
        paths = tuple(
            path for step in steps.values() if isinstance(step, AbstractReportStep) for path in step.report_paths
        )
        assert len(paths) == 1
        assert list((tmp_path / "reports").iterdir()) == list(paths)
        assert paths[0] == ReportArtifactPathResolver(101).resolve(power.experiment_name, power.reports[0])
        original_report = paths[0].read_bytes()
        text = "\n".join(page.extract_text() for page in PdfReader(paths[0]).pages)
        assert "Power estimates" in text and "Wilson" in text
        task = next(item.task for item in plan.items if item.step_id == "calculate_power")
        assert isinstance(task, PowerTask)
        sessions = SQLAlchemySessionManager(power.storage_connection)
        try:
            samples, results = SQLAlchemyGeneratedSampleDAO(sessions), SQLAlchemyPowerResultDAO(sessions)
            snapshots = []
            for series in task.series:
                from pysatl_experiment.factory.criterion import PysatlCriterionFactory

                criterion = PysatlCriterionFactory().create(series.criterion_spec)
                values = np.array(
                    [
                        criterion.execute_statistic(item.sample)
                        for item in samples.read_batch(series.samples, limit=100).items
                    ]
                )
                assert len(values) == 12
                for alpha in task.significance_levels:
                    calibration = results.read_calibration("power", PowerCalibration.key_for(series.calibration, alpha))
                    assert calibration is not None and calibration.source_count == 30
                    snapshots.append(calibration)
                    rejected = int(
                        np.count_nonzero(
                            (values < calibration.lower)
                            if calibration.lower is not None
                            else (values > calibration.upper)
                        )
                    )
                    result = results.read("power", PowerResult.key_for(series, calibration))
                    assert result is not None and result.samples_count == 12 and result.rejected_count == rejected
                    assert f"{rejected / 12:.4f}" in text
            repeated = planner.plan(power)
            assert not any(isinstance(item.task, GenerationTask) for item in repeated.items)
            # A larger shared calibration must not change a resumed experiment's bounds.
            larger = critical.model_copy(
                update={"generate": critical.generate.model_copy(update={"samples_count": 40})}
            )
            prepare_calibration(larger)
            repeated_steps = factory.create_steps(power, execution_id=102)
            executor.execute(planner.plan(power), repeated_steps)
            repeated_paths = tuple(
                path
                for step in repeated_steps.values()
                if isinstance(step, AbstractReportStep)
                for path in step.report_paths
            )
            assert len(repeated_paths) == 1 and repeated_paths[0] != paths[0]
            assert repeated_paths[0] == ReportArtifactPathResolver(102).resolve(power.experiment_name, power.reports[0])
            assert repeated_paths[0].is_file()
            assert paths[0].read_bytes() == original_report
            for snapshot in snapshots:
                assert results.read_calibration("power", snapshot.calibration_id) == snapshot
            # Recalculate one missing aggregate from the saved samples after a failure.
            first = task.series[0]
            snapshot = snapshots[0]
            result_id = PowerResult.key_for(first, snapshot)
            with sessions.engine.begin() as connection:
                connection.exec_driver_sql("DELETE FROM power_result WHERE result_id = ?", (result_id,))
            executor.execute(planner.plan(power), factory.create_steps(power))
            assert results.read("power", result_id) is not None
            overwrite = power.model_copy(update={"run_mode": "overwrite"})
            with (
                patch.object(SQLAlchemyGeneratedSampleDAO, "write_batch", side_effect=RuntimeError("write failed")),
                pytest.raises(RuntimeError, match="write failed"),
            ):
                executor.execute(planner.plan(overwrite), factory.create_steps(overwrite))
            assert results.read("power", result_id) is not None
            assert results.read_calibration("power", snapshot.calibration_id) == snapshot
            assert not any(isinstance(item.task, GenerationTask) for item in planner.plan(power).items)
            executor.execute(planner.plan(overwrite), factory.create_steps(overwrite))
            for snapshot in snapshots:
                updated = results.read_calibration("power", snapshot.calibration_id)
                assert updated is not None and updated.source_count == 40
        finally:
            sessions.close()


def test_missing_calibration_simulates_once_and_reuses_cache(tmp_path: Path) -> None:
    from pysatl_criterion.hypothesis_testing.limit_distribution.base import MonteCarloLimitDistributionResolver

    from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory

    _, power = configurations(tmp_path)
    null_parameters = {"mean": 4.0, "var": 2.0}
    scenarios = [
        scenario.model_copy(
            update={"hypothesis": scenario.hypothesis.model_copy(update={"distribution_params": null_parameters})}
        )
        for scenario in power.scenarios
    ]
    power = power.model_copy(update={"scenarios": scenarios})
    executor = SequentialExperimentExecutor()
    with (
        patch.object(
            MonteCarloLimitDistributionResolver,
            "resolve",
            autospec=True,
            side_effect=MonteCarloLimitDistributionResolver.resolve,
        ) as simulate,
        patch.object(
            PysatlSampleGeneratorFactory,
            "create_native",
            autospec=True,
            side_effect=PysatlSampleGeneratorFactory.create_native,
        ) as create_generator,
    ):
        with PowerExperimentProvider().open(power) as factory:
            plan = factory.create_planner(power).plan(power)
            assert simulate.call_count == 0
            executor.execute(plan, factory.create_steps(power))
            assert simulate.call_count == 4  # Two criteria and two sizes, shared across scenarios and levels.
            null_calls = [
                call for call in create_generator.call_args_list if dict(call.args[1].parameters) == null_parameters
            ]
            assert len(null_calls) == 4
        with PowerExperimentProvider().open(power) as factory:
            executor.execute(factory.create_planner(power).plan(power), factory.create_steps(power))
            assert simulate.call_count == 4
            new_level = power.model_copy(
                update={"execute": power.execute.model_copy(update={"significance_levels": [Decimal("0.1")]})}
            )
            executor.execute(factory.create_planner(new_level).plan(new_level), factory.create_steps(new_level))
            assert simulate.call_count == 4
    with sqlite3.connect(tmp_path / "power.sqlite") as connection:
        assert connection.execute("select count(*) from generated_sample").fetchone()[0] == 48
        assert connection.execute("select count(*) from limit_distributions").fetchone()[0] == 4
        assert connection.execute("select count(*) from critical_values").fetchone()[0] == 12
        assert connection.execute("select distinct monte_carlo_count from critical_values").fetchall() == [(20,)]


def test_retry_after_bound_failure_reuses_persisted_simulation(tmp_path: Path) -> None:
    from pysatl_criterion.hypothesis_testing.distribution_service import DistributionService
    from pysatl_criterion.hypothesis_testing.limit_distribution.base import MonteCarloLimitDistributionResolver

    _, power = configurations(tmp_path)
    power = power.model_copy(update={"reports": []})
    executor = SequentialExperimentExecutor()
    with patch.object(
        MonteCarloLimitDistributionResolver,
        "resolve",
        autospec=True,
        side_effect=MonteCarloLimitDistributionResolver.resolve,
    ) as simulate:
        with PowerExperimentProvider().open(power) as factory:
            with patch.object(DistributionService, "_calculate", side_effect=RuntimeError("bounds failed")):
                with pytest.raises(RuntimeError, match="bounds failed"):
                    executor.execute(factory.create_planner(power).plan(power), factory.create_steps(power))
            assert simulate.call_count == 1
        with sqlite3.connect(tmp_path / "power.sqlite") as connection:
            assert connection.execute("select count(*) from limit_distributions").fetchone()[0] == 1
            assert connection.execute("select count(*) from power_calibration").fetchone()[0] == 0
        with PowerExperimentProvider().open(power) as factory:
            executor.execute(factory.create_planner(power).plan(power), factory.create_steps(power))
        assert simulate.call_count == 4


def test_existing_undersized_source_does_not_trigger_simulation(tmp_path: Path) -> None:
    critical, power = configurations(tmp_path)
    prepare_calibration(critical)
    power = power.model_copy(
        update={
            "execute": power.execute.model_copy(update={"calibration_min_samples": 40}),
            "reports": [],
        }
    )
    with patch(
        "pysatl_criterion.hypothesis_testing.limit_distribution.base.MonteCarloLimitDistributionResolver.resolve",
        side_effect=AssertionError("An unsuitable existing source is not absence"),
    ):
        with PowerExperimentProvider().open(power) as factory:
            with pytest.raises(ValueError, match="outside configured"):
                SequentialExperimentExecutor().execute(
                    factory.create_planner(power).plan(power),
                    factory.create_steps(power),
                )
    with sqlite3.connect(tmp_path / "power.sqlite") as connection:
        assert connection.execute("select distinct monte_carlo_count from limit_distributions").fetchall() == [(30,)]
        assert connection.execute("select count(*) from power_calibration").fetchone()[0] == 0


def test_isolated_failure_leaves_incomplete_aggregate_for_reuse(tmp_path: Path) -> None:
    from pysatl_experiment.service.statistics.criterion_statistic_processor import CriterionStatisticProcessor
    from pysatl_experiment.types import TaskFailurePolicy

    critical, power = configurations(tmp_path)
    prepare_calibration(critical)
    data = power.model_dump(mode="json")
    data["reports"] = []
    data["execute"].update(failure_policy="isolate", failure_threshold=0.1)
    data["generate"].update(failure_policy="isolate", failure_threshold=0.2)
    power = PowerExperimentConfig.model_validate(data)
    with PowerExperimentProvider().open(power) as factory:
        planner = factory.create_planner(power)
        plan = planner.plan(power)
        generate = next(item.task for item in plan.items if isinstance(item.task, GenerationTask))
        assert generate.failure_policy is TaskFailurePolicy.ISOLATE and generate.failure_threshold == 0.2
        executor = SequentialExperimentExecutor()
        with patch.object(CriterionStatisticProcessor, "process", side_effect=[ValueError("bad item")] + [1.0] * 191):
            executor.execute(plan, factory.create_steps(power))
        with sqlite3.connect(tmp_path / "power.sqlite") as connection:
            assert connection.execute("SELECT COUNT(*) FROM power_result").fetchone() == (15,)
            executor.execute(planner.plan(power), factory.create_steps(power))
            assert connection.execute("SELECT COUNT(*) FROM power_result WHERE samples_count = 12").fetchone() == (16,)


def test_monte_carlo_reproduces_cold_catalog_across_runs(tmp_path: Path) -> None:
    def run(name: str, seed: int, workers: int) -> list[bytes]:
        directory = tmp_path / name
        directory.mkdir()
        _, power = configurations(directory, workers)
        power = power.model_copy(
            update={
                "experiment_name": name,
                "generate": power.generate.model_copy(update={"seed": seed, "parallel_workers": workers}),
                "reports": [],
            }
        )
        with PowerExperimentProvider().open(power) as factory:
            SequentialExperimentExecutor().execute(
                factory.create_planner(power).plan(power), factory.create_steps(power)
            )
        with sqlite3.connect(directory / "power.sqlite") as connection:
            rows = connection.execute(
                "SELECT results_statistics FROM limit_distributions ORDER BY criterion_code, sample_size"
            ).fetchall()
            assert len(rows) == 4
            return [row[0] for row in rows]

    reference = run("first", 42, 1)
    assert reference == run("parallel", 42, 2)
    changed = run("changed", 43, 1)
    assert all(a != b for a, b in zip(reference, changed, strict=True))
