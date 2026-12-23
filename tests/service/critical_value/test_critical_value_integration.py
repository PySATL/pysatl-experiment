"""Real checkpoint recovery, shared library storage, quantiles, and report output."""

import sqlite3
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import numpy as np
import pytest
from pypdf import PdfReader

from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.factory.criterion import PysatlCriterionFactory
from pysatl_experiment.factory.provider import CriticalValueExperimentProvider
from pysatl_experiment.persistence.models import (
    CriticalValueResultReference,
)
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyCriticalValueReferenceDAO,
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemySessionManager,
)
from pysatl_experiment.service import AbstractReportStep
from pysatl_experiment.service.execution import SequentialExperimentExecutor
from pysatl_experiment.service.reporting import ReportArtifactPathResolver
from pysatl_experiment.types.configuration import CriticalValueExperimentConfig
from pysatl_experiment.types.planning import CriticalValueTask, GenerationTask


def config_for(tmp_path: Path, workers: int = 1) -> CriticalValueExperimentConfig:
    template = Path(__file__).resolve().parents[3] / "resources/report_templates/critical_value_template.html"
    return CriticalValueExperimentConfig.model_validate(
        {
            "experiment_type": "critical_value",
            "experiment_name": "critical",
            "run_mode": "reuse",
            "storage_connection": f"sqlite:///{tmp_path / 'results.sqlite'}",
            "generate": {"seed": 42, "samples_count": 6, "sample_sizes": [8, 16], "parallel_workers": 1},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}, {"criterion_code": "AD"}],
                }
            ],
            "execute": {
                "significance_levels": [0.05, 0.1],
                "read_batch_size": 3,
                "write_batch_size": 2,
                "parallel_workers": workers,
                "catalog_max_statistics": 100,
            },
            "reports": [
                {
                    "template_path": template,
                    "results_path": tmp_path / "reports",
                    "output_format": "pdf",
                    "report_mode": "without-chart",
                }
            ],
        }
    )


def catalog_rows(path: Path) -> list[tuple[str, int, int, float, float | None, float | None]]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(
            "SELECT criterion_code, sample_size, monte_carlo_count, significance_level, "
            "lower_value, upper_value FROM critical_values ORDER BY criterion_code, sample_size, significance_level"
        ).fetchall()
    finally:
        connection.close()


@pytest.mark.parametrize("workers", [1, 2])
def test_full_run_reuse_gap_levels_and_overwrite(tmp_path: Path, workers: int) -> None:
    config = config_for(tmp_path, workers)
    runtime = CriticalValueExperimentProvider()
    executor = SequentialExperimentExecutor()
    with runtime.open(config) as factory:
        planner = factory.create_planner(config)
        plan = planner.plan(config)
        steps = factory.create_steps(config, execution_id=101)
        assert list(dict.fromkeys(item.step_id for item in plan.items)) == [
            "generate",
            "calculate_critical_values",
            "report",
        ]
        with patch(
            "pysatl_criterion.hypothesis_testing.limit_distribution.base.MonteCarloLimitDistributionResolver.resolve",
            side_effect=AssertionError("Prepared statistics must not trigger another simulation"),
        ):
            executor.execute(plan, steps)
        reports = tuple(
            path for step in steps.values() if isinstance(step, AbstractReportStep) for path in step.report_paths
        )
        assert len(reports) == 1 and reports[0].suffix == ".pdf"
        assert len(PdfReader(reports[0]).pages) >= 1
        assert list((tmp_path / "reports").iterdir()) == list(reports)
        assert reports[0] == ReportArtifactPathResolver(101).resolve(config.experiment_name, config.reports[0])
        original_report = reports[0].read_bytes()
        repeated = planner.plan(config)
        assert not any(isinstance(item.task, GenerationTask) for item in repeated.items)
        task = next(item.task for item in plan.items if isinstance(item.task, CriticalValueTask))
        assert isinstance(task, CriticalValueTask)
        series = task.series[0]
        sessions = SQLAlchemySessionManager(config.storage_connection)
        try:
            dao = SQLAlchemyGeneratedSampleDAO(sessions)
            records = dao.read_batch(series.samples).items
            criterion = PysatlCriterionFactory().create(series.criterion_spec)
            values = [criterion.execute_statistic(record.sample) for record in records]
            expected = float(np.quantile(values, 0.05))
            with sessions.engine.connect() as connection:
                from sqlalchemy import inspect

                assert "criterion_statistic" not in inspect(connection).get_table_names()
            rows = catalog_rows(tmp_path / "results.sqlite")
            matching = [
                row
                for row in rows
                if row[0] == series.calibration.criterion_code
                and row[1] == series.calibration.sample_size
                and float(row[3]) == 0.05
            ]
            assert len(matching) == 1
            assert matching[0][4] == pytest.approx(expected)
            recovery = planner.plan(config)
            repeated_steps = factory.create_steps(config, execution_id=102)
            executor.execute(recovery, repeated_steps)
            repeated_paths = tuple(
                path
                for step in repeated_steps.values()
                if isinstance(step, AbstractReportStep)
                for path in step.report_paths
            )
            assert len(repeated_paths) == 1 and repeated_paths[0] != reports[0]
            assert repeated_paths[0] == ReportArtifactPathResolver(102).resolve(
                config.experiment_name, config.reports[0]
            )
            assert repeated_paths[0].is_file()
            assert reports[0].read_bytes() == original_report
            assert dao.read_batch(series.samples).items == records
            assert catalog_rows(tmp_path / "results.sqlite") == rows
            levels = config.model_copy(
                update={"execute": config.execute.model_copy(update={"significance_levels": [Decimal("0.2")]})}
            )
            level_plan = planner.plan(levels)
            assert not any(isinstance(item.task, GenerationTask) for item in level_plan.items)
            executor.execute(level_plan, factory.create_steps(levels))
            assert len(catalog_rows(tmp_path / "results.sqlite")) == 12
            results = SQLAlchemyCriticalValueReferenceDAO(sessions)
            result_key = CriticalValueResultReference.key_for(series, Decimal("0.05"))
            assert results.read("critical", result_key) is not None
            foreign_result = CriticalValueResultReference("other", result_key, "foreign-calculation")
            results.write_batch([foreign_result])
            overwrite = config.model_copy(update={"run_mode": "overwrite"})
            saved_catalog = catalog_rows(tmp_path / "results.sqlite")
            cleanup = planner.plan(overwrite).items[0]
            assert cleanup.step_id == "delete"
            factory.create_steps(overwrite)[cleanup.step_id].execute(cleanup.task)
            assert catalog_rows(tmp_path / "results.sqlite") == saved_catalog
            assert results.read("critical", result_key) is None
            assert results.read("other", result_key) == foreign_result
            executor.execute(planner.plan(overwrite), factory.create_steps(overwrite))
        finally:
            sessions.close()


def test_default_run_publishes_to_catalog(tmp_path: Path) -> None:
    config = config_for(tmp_path)
    with CriticalValueExperimentProvider().open(config) as factory:
        plan = factory.create_planner(config).plan(config)
        assert "publish_calibrations" not in [item.step_id for item in plan.items]
        SequentialExperimentExecutor().execute(plan, factory.create_steps(config))
    assert catalog_rows(tmp_path / "results.sqlite")
    assert len(list((tmp_path / "reports").glob("*.pdf"))) == 1


def test_report_uses_accepted_library_source_and_survives_catalog_replacement(tmp_path: Path) -> None:
    """Use actual accepted counts and keep references stable across later source changes."""
    from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionModel
    from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
    from pysatl_criterion.persistence.sqlalchemy.storage import DistributionStorage

    from pysatl_experiment.service.criterion import PysatlCriticalValueService

    base = config_for(tmp_path)
    config = base.model_copy(
        update={
            "generate": base.generate.model_copy(update={"sample_sizes": [8]}),
            "scenarios": [base.scenarios[0].model_copy(update={"criteria": [base.scenarios[0].criteria[0]]})],
        }
    )
    sessions = SQLAlchemySessionManager(config.storage_connection)
    catalog = AlchemyDatabase(config.storage_connection)
    try:
        with CriticalValueExperimentProvider().open(config) as factory:
            plan = factory.create_planner(config).plan(config)
            task = next(item.task for item in plan.items if isinstance(item.task, CriticalValueTask))
            assert isinstance(task, CriticalValueTask)
            series = task.series[0]
            criteria = PysatlCriterionFactory()
            native = criteria.create_native(series.criterion_spec)
            storage = DistributionStorage(catalog)
            storage.insert(LimitDistributionModel.from_statistic(native, 8, [0.1] * 9))
            SequentialExperimentExecutor().execute(plan, factory.create_steps(config))
            references = SQLAlchemyCriticalValueReferenceDAO(sessions)
            reference = references.read("critical", CriticalValueResultReference.key_for(series, Decimal("0.05")))
            assert reference is not None
            calculations = PysatlCriticalValueService(
                catalog, criteria, SQLAlchemyGeneratedSampleDAO(sessions), BatchRunnerFactory()
            )
            original = calculations.read(reference.calculation_id, series, Decimal("0.05"))
            assert original.samples_count == 9
            assert original.lower == pytest.approx(0.1)
            assert original.source_id and original.calculation_id == reference.calculation_id
            storage.insert(LimitDistributionModel.from_statistic(native, 8, [0.9] * 12))
            assert calculations.read(reference.calculation_id, series, Decimal("0.05")) == original
            repeat = factory.create_planner(config).plan(config)
            SequentialExperimentExecutor().execute(repeat, factory.create_steps(config))
            assert references.read("critical", reference.work_id) == reference
            overwrite = config.model_copy(update={"run_mode": "overwrite"})
            cleanup = factory.create_planner(overwrite).plan(overwrite).items[0]
            factory.create_steps(overwrite)[cleanup.step_id].execute(cleanup.task)
            assert references.read("critical", reference.work_id) is None
            assert calculations.read(reference.calculation_id, series, Decimal("0.05")) == original
    finally:
        catalog.dispose()
        sessions.close()


def test_critical_bounds_follow_each_criterion_in_catalog_and_html(tmp_path: Path) -> None:
    """Check both tails against independent sample quantiles in a single mixed report."""
    data = config_for(tmp_path).model_dump()
    data["generate"].update(sample_sizes=[32], samples_count=50)
    data["scenarios"][0]["criteria"] = [{"criterion_code": code} for code in ("SW", "AD", "SKEW")]
    data["reports"][0]["output_format"] = "html"
    config = CriticalValueExperimentConfig.model_validate(data)
    with CriticalValueExperimentProvider().open(config) as factory:
        plan = factory.create_planner(config).plan(config)
        task = next(item.task for item in plan.items if isinstance(item.task, CriticalValueTask))
        assert isinstance(task, CriticalValueTask)
        SequentialExperimentExecutor().execute(plan, factory.create_steps(config, execution_id=165))

    report = ReportArtifactPathResolver(165).resolve(config.experiment_name, config.reports[0])
    html = report.read_text(encoding="utf-8")
    # Only the table generated by the bundled template and this test is parsed.
    fragment = html[html.index("<table") : html.index("</table>") + len("</table>")]
    table = ElementTree.fromstring(fragment)  # noqa: S314
    rows = [[cell.text for cell in row.findall("td")] for row in table.findall(".//tr") if row.find("td") is not None]
    stored = catalog_rows(tmp_path / "results.sqlite")
    assert len(rows) == len(stored) == 6
    reported = {(row[1], float(row[4] or "")): row[5:8] for row in rows}
    catalog = {(code, size, count, level): (low, high) for code, size, count, level, low, high in stored}

    sessions = SQLAlchemySessionManager(config.storage_connection)
    try:
        samples = SQLAlchemyGeneratedSampleDAO(sessions).read_batch(task.series[0].samples).items
    finally:
        sessions.close()
    assert len(samples) == 50
    criteria = PysatlCriterionFactory()
    series = {item.criterion_spec.criterion_code: item for item in task.series}
    for code, direction in (("SW", "left"), ("AD", "right"), ("SKEW", "two_tailed")):
        item = series[code]
        criterion = criteria.create(item.criterion_spec)
        values = [criterion.execute_statistic(record.sample) for record in samples]
        for alpha in (0.05, 0.1):
            tail = alpha / 2 if direction == "two_tailed" else alpha
            lower = None if direction == "right" else float(np.quantile(values, tail))
            upper = None if direction == "left" else float(np.quantile(values, 1 - tail))
            bounds = catalog[item.calibration.criterion_code, 32, 50, alpha]
            assert bounds[0] == (None if lower is None else pytest.approx(lower))
            assert bounds[1] == (None if upper is None else pytest.approx(upper))
            assert reported[code, alpha] == [
                direction,
                "—" if lower is None else f"{lower:.6g}",
                "—" if upper is None else f"{upper:.6g}",
            ]
