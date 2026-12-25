"""Publish efficiency reports from saved estimates without recomputation."""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pytest
from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.efficiency.efficiency_report_step import EfficiencyReportStep
from pysatl_experiment.service.reporting import ReportArtifactPathResolver
from pysatl_experiment.types.configuration import DistributionConfig, ReportConfig
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.efficiency.power_point import PowerPoint
from pysatl_experiment.types.planning.efficiency_report_task import EfficiencyReportTask
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask


class _Results(AbstractEfficiencyResultDAO):
    def __init__(self, values: Mapping[tuple[str, str], EfficiencyEstimate | BahadurEstimate]) -> None:
        self.values = dict(values)

    @override
    def read(self, experiment_name: str, result_id: str) -> EfficiencyEstimate | BahadurEstimate | None:
        return self.values.get((experiment_name, result_id))

    @override
    def write_batch(
        self,
        experiment_name: str,
        source_execution_id: int,
        estimates: Mapping[str, EfficiencyEstimate | BahadurEstimate],
    ) -> None:
        for result_id, estimate in estimates.items():
            self.values[(experiment_name, result_id)] = estimate

    @override
    def delete(self, experiment_name: str) -> None:
        self.values = {key: value for key, value in self.values.items() if key[0] != experiment_name}


def _distribution() -> DistributionConfig:
    return DistributionConfig(distribution_type="normal", distribution_params={"mean": 0, "var": 1})


def _efficiency_task(result_id: str) -> EfficiencyTask:
    curve = EfficiencyCurve(result_id, 1, Decimal("0.05"), ())
    return EfficiencyTask("exp", curve, ("hl", "numeric"), 0.4, _distribution(), _distribution())


def _report(
    tmp_path: Path, body: str, *, report_mode: str = "without-chart", name: str = "report.html"
) -> ReportConfig:
    template = tmp_path / name
    template.write_text(body, encoding="utf-8")
    return ReportConfig(
        template_path=template,
        results_path=tmp_path / "reports",
        report_mode="with-chart" if report_mode == "with_chart" else "without-chart",
        output_format="html",
    )


class _Converter(AbstractHTMLToPDFConverter):
    @override
    def convert(self, source_html: Path, destination_pdf: Path) -> None:
        raise AssertionError("HTML reports must not invoke PDF conversion")


def _step(results: _Results, execution_id: int = 5) -> EfficiencyReportStep:
    return EfficiencyReportStep(results, _Converter(), execution_id)


def test_step_publishes_efficiency_estimates_and_tracks_artifact_path(tmp_path: Path) -> None:
    body = (
        "{% for task, estimate, chart in estimates %}"
        "{{ report_name }}|{{ task.result_id }}|{{ '%.3f' | format(estimate.rho) }}|"
        "{{ estimate.analytic }}|{{ chart or 'NO_CHART' }}\n"
        "{% endfor %}"
    )
    report = _report(tmp_path, body)
    first = _efficiency_task("first")
    second = _efficiency_task("second")
    points = (PowerPoint(8, "r8", 10, 4), PowerPoint(16, "r16", 10, 8))
    values = {
        ("exp", "first"): EfficiencyEstimate(0.5, 0.1, (0.3, 0.7), points, 0.25),
        ("exp", "second"): EfficiencyEstimate(0.75, 0.1, (0.55, 0.95), points),
    }
    step = _step(_Results(values))
    step.execute(EfficiencyReportTask("exp", report, (first, second)))

    output = ReportArtifactPathResolver(5).resolve("exp", report)
    assert step.report_paths == (output,)
    assert output.is_file()
    content = output.read_text(encoding="utf-8")
    assert "exp|first|0.500|0.25|NO_CHART" in content
    assert "exp|second|0.750|None|NO_CHART" in content


def test_step_embeds_chart_only_for_with_chart_mode(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        "{% for task, estimate, chart in estimates %}{{ chart or 'NO_CHART' }}{% endfor %}",
        report_mode="with_chart",
    )
    points = (PowerPoint(8, "r8", 10, 4), PowerPoint(16, "r16", 10, 8))
    step = _step(_Results({("exp", "first"): EfficiencyEstimate(0.5, 0.1, (0.3, 0.7), points, 0.25)}))
    step.execute(EfficiencyReportTask("exp", report, (_efficiency_task("first"),)))
    content = step.report_paths[0].read_text(encoding="utf-8")
    assert content.startswith("data:image/png;base64,")


def test_step_fails_without_saved_estimate_or_matching_task(tmp_path: Path) -> None:
    report = _report(tmp_path, "{% for task, estimate, chart in estimates %}{{ estimate.rho }}{% endfor %}")
    step = _step(_Results({}))
    task = EfficiencyReportTask("exp", report, (_efficiency_task("missing"),))

    with pytest.raises(ValueError, match="Missing saved efficiency estimate missing"):
        step.execute(task)
    assert step.report_paths == ()
    assert not ReportArtifactPathResolver(5).resolve("exp", report).exists()

    with pytest.raises(TypeError, match="EfficiencyReportTask"):
        step.execute(object())  # type: ignore[arg-type]
    assert step.report_paths == ()
