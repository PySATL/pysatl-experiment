"""Complete-series validation and atomic templated report artifacts."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from unittest.mock import create_autospec, patch

import pytest
from typing_extensions import override

from pysatl_experiment.factory import PysatlCriterionFactory
from pysatl_experiment.persistence import AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models import (
    DataBatch,
    GeneratedSampleKey,
    TimeComplexityResult,
    TimeComplexityResultKey,
)
from pysatl_experiment.persistence.queries import GeneratedSampleQuery, TimeComplexityResultQuery
from pysatl_experiment.service import AbstractTimeComplexityReportRenderer
from pysatl_experiment.service.reporting import JinjaTimeComplexityReportRenderer, TimeComplexityReportStep
from pysatl_experiment.types.configuration import CriterionConfig, DistributionConfig, MeasurementConfig, ReportConfig
from pysatl_experiment.types.planning import TimeComplexityReportSeries, TimeComplexityReportTask
from pysatl_experiment.types.reporting import TimeComplexityReportCurve


@pytest.fixture
def task(tmp_path: Path) -> TimeComplexityReportTask:
    criterion = CriterionConfig(criterion_code="SW")
    spec = PysatlCriterionFactory().resolve("normal", criterion)
    query = TimeComplexityResultQuery(
        samples=GeneratedSampleQuery(
            experiment_name="experiment", series_id="series", sample_size=8, sample_index_start=0, sample_index_stop=2
        ),
        criterion_id=spec.criterion_id,
        measurement_id="protocol",
    )
    series = TimeComplexityReportSeries(
        "normal", "normal", DistributionConfig(distribution_type="normal"), criterion, query, spec
    )
    template = tmp_path / "template.html"
    template.write_text("{{ report_name }} {{ report_data|length }} {{ plot_image or '' }}", encoding="utf-8")
    return TimeComplexityReportTask(
        "experiment",
        ReportConfig(template_path=template, results_path=tmp_path / "reports", report_mode="without-chart"),
        (series,),
        MeasurementConfig(mode="single_call", process_runs=2, repeats_per_sample=2),
        1,
    )


def test_report_aggregates_per_call_durations_without_materializing_full_data(task: TimeComplexityReportTask) -> None:
    dao = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    renderer = create_autospec(AbstractTimeComplexityReportRenderer, instance=True)
    renderer.render.return_value = task.report.results_path / "report.html"

    def read(
        query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResult]:
        assert limit == 1 and query.samples.sample_index_start is not None
        assert query.samples.sample_index_stop == query.samples.sample_index_start + 1
        assert query.criterion_id is not None and query.measurement_id is not None
        assert query.process_run is not None and query.repeat_index is not None
        key = TimeComplexityResultKey(
            GeneratedSampleKey("experiment", "series", 8, query.samples.sample_index_start),
            query.criterion_id,
            query.measurement_id,
            query.process_run,
            query.repeat_index,
        )
        return DataBatch((TimeComplexityResult(key, elapsed_ns=4_000_000, calls_count=2),))

    dao.read_batch.side_effect = read
    step = TimeComplexityReportStep(dao, renderer, execution_id=101)
    step.execute(task)
    assert renderer.render.call_args.kwargs["execution_id"] == 101
    curves = renderer.render.call_args.args[1]
    assert list(curves.values()) == [((8, pytest.approx(0.002)),)]
    assert dao.read_batch.call_count == 8
    assert step.report_paths == (renderer.render.return_value,)


@pytest.mark.parametrize("size", [16, 256])
@pytest.mark.parametrize("multiple", [False, True])
def test_report_labels_use_linear_series_reads(task: TimeComplexityReportTask, size: int, multiple: bool) -> None:
    reads = 0

    class CountingSeries(tuple[TimeComplexityReportSeries, ...]):
        @override
        def __iter__(self) -> Iterator[TimeComplexityReportSeries]:
            nonlocal reads
            for item in super().__iter__():
                reads += 1
                yield item

    base = task.series[0]
    query = base.results
    series = CountingSeries(
        replace(
            base,
            scenario_name="shift" if multiple and i % 2 else "normal",
            results=replace(query, samples=replace(query.samples, sample_size=8 + i)),
        )
        for i in range(size)
    )
    renderer = create_autospec(AbstractTimeComplexityReportRenderer, instance=True)
    renderer.render.return_value = task.report.results_path / "report.html"
    step = TimeComplexityReportStep(create_autospec(AbstractTimeComplexityResultDAO, instance=True), renderer)
    with patch.object(step, "_mean", return_value=0.002):
        step.execute(replace(task, series=series))

    # The first mismatch ends the scan before the main pass.
    assert reads <= size + (2 if multiple else size)
    curves = renderer.render.call_args.args[1]
    expected = {"normal": "normal / SW", "shift": "shift / SW"} if multiple else {"normal": "SW"}
    assert {curve.identity[0]: curve.short_label for curve in curves} == expected
    assert sum(len(points) for points in curves.values()) == size


def test_incomplete_results_do_not_render_an_artifact(task: TimeComplexityReportTask) -> None:
    dao = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    dao.read_batch.return_value = DataBatch(())
    renderer = create_autospec(AbstractTimeComplexityReportRenderer, instance=True)
    step = TimeComplexityReportStep(dao, renderer)
    with pytest.raises(ValueError, match="Incomplete"):
        step.execute(task)
    renderer.render.assert_not_called()
    assert step.report_paths == ()


def test_distinct_templates_escape_labels_and_preserve_existing_report_on_failure(
    task: TimeComplexityReportTask,
) -> None:
    from jinja2 import UndefinedError

    renderer = JinjaTimeComplexityReportRenderer()
    first = renderer.render(replace(task, experiment_name="<unsafe>"), {})
    assert "&lt;unsafe&gt;" in first.read_text(encoding="utf-8")
    second_template = task.report.template_path.parent / "second.html"
    second_template.write_text("Second {{ report_name }}", encoding="utf-8")
    second = renderer.render(
        replace(task, report=task.report.model_copy(update={"template_path": second_template})), {}
    )
    assert first != second
    original = second.read_text(encoding="utf-8")
    second_template.write_text("partial {{ missing }}", encoding="utf-8")
    with pytest.raises(UndefinedError):
        renderer.render(replace(task, report=task.report.model_copy(update={"template_path": second_template})), {})
    assert second.read_text(encoding="utf-8") == original
    assert len(list(task.report.results_path.iterdir())) == 2


def test_chart_is_embedded_when_requested(task: TimeComplexityReportTask) -> None:
    task = replace(task, report=task.report.model_copy(update={"report_mode": "with-chart"}))
    curve = TimeComplexityReportCurve(("scenario", "series", "criterion", "protocol"), "test")
    output = JinjaTimeComplexityReportRenderer().render(task, {curve: ((8, 0.001), (16, 0.002))})
    assert "data:image/png;base64," in output.read_text(encoding="utf-8")


def test_pdf_is_converted_from_temporary_html_and_keeps_only_pdf(task: TimeComplexityReportTask) -> None:
    from pypdf import PdfReader

    from pysatl_experiment.service.reporting import Xhtml2PDFConverter

    task = replace(task, report=task.report.model_copy(update={"output_format": "pdf"}))
    output = JinjaTimeComplexityReportRenderer(pdf_converter=Xhtml2PDFConverter()).render(task, {})
    assert output.suffix == ".pdf"
    assert output.read_bytes().startswith(b"%PDF-")
    assert "experiment" in (PdfReader(output).pages[0].extract_text() or "")
    assert list(task.report.results_path.iterdir()) == [output]


def test_pdf_conversion_failure_preserves_previous_document(tmp_path: Path) -> None:
    from pysatl_experiment.exception import ReportRenderError
    from pysatl_experiment.service.reporting import Xhtml2PDFConverter

    source = tmp_path / "report.html"
    source.write_text("<html><body>Report</body></html>", encoding="utf-8")
    output = tmp_path / "report.pdf"
    output.write_bytes(b"previous report")
    with patch("xhtml2pdf.pisa.CreatePDF") as convert:
        convert.return_value.err = 1
        with pytest.raises(ReportRenderError):
            Xhtml2PDFConverter().convert(source, output)
    assert output.read_bytes() == b"previous report"
    assert {path.name for path in tmp_path.iterdir()} == {"report.html", "report.pdf"}


def test_builtin_pdf_has_chart_and_two_readable_pages(task: TimeComplexityReportTask) -> None:
    from pypdf import PdfReader

    from pysatl_experiment.service.reporting import Xhtml2PDFConverter

    template = Path(__file__).resolve().parents[3] / "resources/report_templates/tc_template.html"
    task = replace(
        task,
        report=task.report.model_copy(
            update={
                "output_format": "pdf",
                "report_mode": "with-chart",
                "template_path": template,
            }
        ),
    )
    curve = TimeComplexityReportCurve(("normal", "series", "criterion", "protocol"), "Normal / SW", "SW")
    output = JinjaTimeComplexityReportRenderer(pdf_converter=Xhtml2PDFConverter()).render(
        task,
        {
            curve: ((8, 0.000025), (16, 0.000035)),
        },
    )
    pdf = PdfReader(output)
    assert len(pdf.pages) == 2
    assert "Time complexity" in (pdf.pages[0].extract_text() or "")
    assert "Measurement protocol" in (pdf.pages[1].extract_text() or "")
    assert "25.00" in (pdf.pages[1].extract_text() or "")
    assert len(pdf.pages[0].images) > 0


def test_failed_pdf_rendering_cleans_intermediate_html(task: TimeComplexityReportTask) -> None:
    from pysatl_experiment.exception import ReportRenderError
    from pysatl_experiment.service import AbstractHTMLToPDFConverter

    converter = create_autospec(AbstractHTMLToPDFConverter, instance=True)
    converter.convert.side_effect = ReportRenderError("conversion failed")
    task = replace(task, report=task.report.model_copy(update={"output_format": "pdf"}))
    with pytest.raises(ReportRenderError, match="conversion failed"):
        JinjaTimeComplexityReportRenderer(pdf_converter=converter).render(task, {})
    assert list(task.report.results_path.iterdir()) == []


def test_report_paths_separate_executions_templates_modes_and_formats(task: TimeComplexityReportTask) -> None:
    from pysatl_experiment.service.reporting import ReportArtifactPathResolver

    first = ReportArtifactPathResolver(101)
    second = ReportArtifactPathResolver(102)
    reports = [
        task.report,
        task.report.model_copy(update={"template_path": task.report.template_path.parent / "other" / "template.html"}),
        task.report.model_copy(update={"report_mode": "with-chart"}),
        task.report.model_copy(update={"output_format": "pdf"}),
    ]
    paths = {resolver.resolve("experiment", report) for resolver in (first, second) for report in reports}
    assert len(paths) == 8
    assert all(path.parent == task.report.results_path for path in paths)
    path = first.resolve("experiment", task.report)
    assert path.name.startswith("experiment-")
    assert len(path.stem.removeprefix("experiment-")) == 20
    assert path == ReportArtifactPathResolver(101).resolve("experiment", task.report)
    assert not task.report.results_path.exists()


def test_renderer_keeps_previous_execution_report(task: TimeComplexityReportTask) -> None:
    renderer = JinjaTimeComplexityReportRenderer()
    first = renderer.render(task, {}, execution_id=101)
    original = first.read_bytes()
    task.report.template_path.write_text("New report {{ report_name }}", encoding="utf-8")
    second = renderer.render(task, {}, execution_id=102)
    assert first != second
    assert first.read_bytes() == original
    assert second.read_text(encoding="utf-8") == "New report experiment"


@pytest.mark.parametrize("multiple", [False, True])
def test_parameter_variants_in_html_and_legend(task: TimeComplexityReportTask, multiple: bool) -> None:
    from matplotlib.figure import Figure

    factory = PysatlCriterionFactory()
    base = task.series[0]
    series = []
    for weighted in (False, True):
        criterion = CriterionConfig(criterion_code="RJ", parameters={"weighted": True} if weighted else {})
        spec = factory.resolve("normal", criterion)
        for size in (8, 16):
            query = replace(
                base.results, criterion_id=spec.criterion_id, samples=replace(base.results.samples, sample_size=size)
            )
            series.append(replace(base, criterion=criterion, criterion_spec=spec, results=query))

    prefix = "normal / " if multiple else ""
    expected = [f"{prefix}RJ (weighted=false)", f"{prefix}RJ (weighted=true)"]
    if multiple:
        series.append(replace(series[0], scenario_name="other"))
        expected.append("other / RJ")

    template = Path(__file__).resolve().parents[3] / "resources/report_templates/tc_template.html"
    report = task.report.model_copy(update={"template_path": template, "report_mode": "with-chart"})
    step = TimeComplexityReportStep(
        create_autospec(AbstractTimeComplexityResultDAO, instance=True), JinjaTimeComplexityReportRenderer()
    )
    with patch.object(step, "_mean", return_value=0.002), patch.object(Figure, "legend", autospec=True) as legend:
        step.execute(replace(task, series=tuple(series), report=report))
    assert legend.call_args.args[2] == expected
    html = step.report_paths[0].read_text(encoding="utf-8")
    for label in expected:
        assert html.count(f'<td class="name">{label}</td>') == 1
