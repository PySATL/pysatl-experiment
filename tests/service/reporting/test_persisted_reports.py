"""All report steps rebuild artifacts from durable results after runtime disposal."""

import sqlite3
from pathlib import Path
from typing import TypeVar

from pysatl_experiment.factory.abstract_experiment_runtime_factory import AbstractExperimentRuntimeFactory
from pysatl_experiment.factory.provider import (
    CriticalValueExperimentProvider,
    PowerExperimentProvider,
    TimeComplexityExperimentProvider,
)
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.execution import SequentialExperimentExecutor
from pysatl_experiment.types.configuration import (
    AbstractExperimentConfig,
    CriticalValueExperimentConfig,
    PowerExperimentConfig,
    TimeComplexityExperimentConfig,
)


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


def rebuild_after_disposal(config: ConfigT, runtime: AbstractExperimentRuntimeFactory[ConfigT], database: Path) -> None:
    """Discard compute components and source observations before rebuilding a report."""
    with runtime.open(config) as factory:
        with factory.create_planner(config).plan(config) as plan:
            steps = factory.create_steps(config, execution_id=1)
            SequentialExperimentExecutor().execute(plan, steps)
            reports = [item.task for item in plan.items if isinstance(steps[item.step_id], AbstractReportStep)]
            first = next(step for step in steps.values() if isinstance(step, AbstractReportStep))
            expected = first.report_paths[0].read_text(encoding="utf-8")
    with sqlite3.connect(database) as connection:
        # Reports must use saved results, not recompute from these observations or the catalog.
        connection.execute("DELETE FROM generated_sample")
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("limit_distributions", "critical_values"):
            if table in tables:
                connection.execute(f"DELETE FROM {table}")
    with runtime.open(config) as factory:
        steps = factory.create_steps(config, execution_id=2)
        report = next(step for step in steps.values() if isinstance(step, AbstractReportStep))
        for task in reports:
            report.execute(task)
        assert len(report.report_paths) == 1
        assert report.report_paths[0].read_text(encoding="utf-8") == expected


def test_critical_value_report_rebuilds_from_native_archives(tmp_path: Path) -> None:
    template = tmp_path / "critical.html"
    template.write_text(
        "{{ report_name }}{% for item in estimates %} {{ item.significance_level }}:{{ item.lower }}{% endfor %}"
        " {{ estimates|length }}",
        encoding="utf-8",
    )
    config = CriticalValueExperimentConfig.model_validate(
        {
            "experiment_name": "critical",
            "run_mode": "reuse",
            "storage_connection": f"sqlite:///{tmp_path / 'data.sqlite'}",
            "generate": {"seed": 42, "samples_count": 4, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"significance_levels": [0.05, 0.1]},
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
    rebuild_after_disposal(config, CriticalValueExperimentProvider(), tmp_path / "data.sqlite")


def test_power_report_rebuilds_from_frozen_calibration_and_counts(tmp_path: Path) -> None:
    template = tmp_path / "power.html"
    template.write_text(
        "{{ report_name }}{% for item in estimates %} {{ item.calibration.significance_level }}:"
        "{{ item.power }}:{{ item.lower }}:{{ item.upper }}:{{ item.calibration.lower }}{% endfor %}",
        encoding="utf-8",
    )
    config = PowerExperimentConfig.model_validate(
        {
            "experiment_name": "power",
            "run_mode": "reuse",
            "storage_connection": f"sqlite:///{tmp_path / 'data.sqlite'}",
            "generate": {"seed": 42, "samples_count": 4, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "alternative",
                    "hypothesis": {"distribution_type": "normal"},
                    "distribution": {"distribution_type": "uniform"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"significance_levels": [0.05, 0.1], "calibration_min_samples": 4},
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
    rebuild_after_disposal(config, PowerExperimentProvider(), tmp_path / "data.sqlite")


def test_time_complexity_report_rebuilds_from_saved_measurements(tmp_path: Path) -> None:
    template = tmp_path / "timing.html"
    template.write_text("{{ report_name }} {{ report_data }}", encoding="utf-8")
    config = TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "timing",
            "run_mode": "reuse",
            "storage_connection": f"sqlite:///{tmp_path / 'data.sqlite'}",
            "generate": {"seed": 42, "samples_count": 2, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"measurement": {"mode": "single_call", "warmup_calls": 0, "repeats_per_sample": 1}},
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
    rebuild_after_disposal(
        config, TimeComplexityExperimentProvider(measurement_environment="test"), tmp_path / "data.sqlite"
    )
