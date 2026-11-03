"""Stream a Jinja HTML report with optional embedded timing curves."""

import base64
from collections.abc import Mapping
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from typing_extensions import override

from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.abstract_time_complexity_report_renderer import AbstractTimeComplexityReportRenderer
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.reporting.jinja_report_publisher import JinjaReportPublisher
from pysatl_experiment.service.reporting.report_artifact_path_resolver import ReportArtifactPathResolver
from pysatl_experiment.types.planning.time_complexity_report_task import TimeComplexityReportTask
from pysatl_experiment.types.reporting.time_complexity_report_curve import TimeComplexityReportCurve


class JinjaTimeComplexityReportRenderer(AbstractTimeComplexityReportRenderer):
    """Render a final artifact; PDF conversion uses temporary HTML only.

    Templates are trusted local application code. No raw measurement collection is
    provided. Distinct template paths and modes use distinct output filenames.
    """

    def __init__(
        self,
        *,
        pdf_converter: AbstractHTMLToPDFConverter | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._publisher = JinjaReportPublisher(pdf_converter)
        self._artifacts = ReportArtifactPathResolver()

    @override
    def render(
        self,
        task: TimeComplexityReportTask,
        curves: Mapping[TimeComplexityReportCurve, tuple[tuple[int, float], ...]],
        *,
        execution_id: int | None = None,
    ) -> Path:
        """Preserve an existing report if rendering fails before atomic replacement."""
        with self._progress.open("Report rendering") as scope:
            template = self._publisher.template(task.report)
            scope.phase("Preparing chart")
            image = self._chart(curves) if task.report.report_mode == "with-chart" else None
            stream = template.generate(
                report_name=task.experiment_name,
                report_data=curves,
                sizes=sorted({size for points in curves.values() for size, _ in points}),
                plot_image=image,
                timestamp=datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC"),
                measurement=task.measurement,
                scenarios=tuple(dict.fromkeys(series.scenario_name for series in task.series)),
                sample_counts=tuple(
                    sorted(
                        {
                            series.results.samples.sample_index_stop - series.results.samples.sample_index_start
                            for series in task.series
                            if series.results.samples.sample_index_stop is not None
                            and series.results.samples.sample_index_start is not None
                        }
                    )
                ),
            )
            artifacts = ReportArtifactPathResolver(execution_id) if execution_id is not None else self._artifacts
            output = artifacts.resolve(task.experiment_name, task.report)
            return self._publisher.publish(task.report, stream, output, progress=scope)

    @staticmethod
    def _chart(curves: Mapping[TimeComplexityReportCurve, tuple[tuple[int, float], ...]]) -> str:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

        palette = (
            "#087f8c",
            "#4254c5",
            "#d97706",
            "#9b3e84",
            "#258551",
            "#d04e4e",
            "#607d9c",
            "#7652aa",
            "#958018",
            "#348fc3",
        )
        figure = Figure(figsize=(11.2, 5.7), facecolor="white")
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        axes.set_facecolor("#f8fafc")
        sizes = sorted({size for points in curves.values() for size, _ in points})
        logarithmic = any(seconds > 0 for points in curves.values() for _, seconds in points)
        for index, (curve, points) in enumerate(curves.items()):
            axes.plot(
                [size for size, _ in points],
                [seconds * 1000 if seconds > 0 or not logarithmic else float("nan") for _, seconds in points],
                color=palette[index % len(palette)],
                linewidth=2,
                marker="o",
                markersize=5,
                markeredgecolor="white",
                markeredgewidth=0.8,
                label=curve.short_label or curve.label,
            )
        if sizes and all(size > 0 for size in sizes):
            axes.set_xscale("log", base=2)
            axes.xaxis.set_major_locator(FixedLocator(sizes))
            axes.xaxis.set_major_formatter(FuncFormatter(lambda value, position: f"{value:g}"))
        if logarithmic:
            axes.set_yscale("log")
        axes.yaxis.set_major_formatter(
            FuncFormatter(lambda value, position: f"{value * 1000:g} µs" if 0 < value < 1 else f"{value:g} ms")
        )
        axes.yaxis.set_minor_formatter(NullFormatter())
        axes.set_xlabel("Sample size · number of observations", fontsize=10, color="#475569", labelpad=10)
        axes.tick_params(axis="both", labelsize=9, colors="#475569", length=0, pad=8)
        axes.grid(axis="y", which="major", color="#dbe3ec", linewidth=0.8)
        axes.grid(axis="x", which="major", color="#e9eef4", linewidth=0.6)
        axes.set_axisbelow(True)
        for spine in axes.spines.values():
            spine.set_visible(False)
        figure.text(0.09, 0.95, "Runtime scaling", fontsize=18, fontweight="bold", color="#15263e")
        subtitle = "Mean time per statistic call · lower is faster"
        if logarithmic:
            subtitle += " · logarithmic time axis"
        figure.text(0.09, 0.905, subtitle, fontsize=10, color="#64748b")
        if curves:
            handles, labels = axes.get_legend_handles_labels()
            figure.legend(
                handles,
                labels,
                loc="lower center",
                bbox_to_anchor=(0.53, 0.025),
                ncol=min(5, len(curves)),
                frameon=False,
                fontsize=9,
                handlelength=2.4,
                columnspacing=2,
                labelspacing=1,
            )
        figure.subplots_adjust(left=0.09, right=0.975, top=0.85, bottom=0.24)
        with BytesIO() as buffer:
            figure.savefig(buffer, format="png", dpi=180, facecolor="white")
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
