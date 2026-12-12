"""PDF reporting of power and conditional binomial uncertainty."""

import base64
from collections.abc import Sequence
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from typing_extensions import override

from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.reporting.jinja_report_publisher import JinjaReportPublisher
from pysatl_experiment.service.reporting.report_artifact_path_resolver import ReportArtifactPathResolver
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.power_report_task import PowerReportTask
from pysatl_experiment.types.power.power_estimate import PowerEstimate
from pysatl_experiment.types.power.power_series import PowerSeries


class PowerReportStep(AbstractReportStep):
    """Render a selected HTML template and keep only the configured final artifact."""

    def __init__(
        self,
        results: AbstractPowerResultDAO,
        converter: AbstractHTMLToPDFConverter,
        *,
        execution_id: int | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._reader = PowerResultReader(results)
        self._publisher = JinjaReportPublisher(converter)
        self._artifacts = ReportArtifactPathResolver(execution_id)
        self._paths: list[Path] = []

    @property
    @override
    def report_paths(self) -> tuple[Path, ...]:
        """Return successfully generated artifacts."""
        return tuple(self._paths)

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Create a report without rereading or changing calibration-catalog data."""
        if not isinstance(task, PowerReportTask):
            raise TypeError("Power reporting requires PowerReportTask")
        with self._progress.open("Report") as scope:
            scope.phase("Reading saved results")
            estimates = tuple(self._reader.iterate(task))
            if not estimates:
                raise ValueError("No saved results are selected for this report")
            template = self._publisher.template(task.report)
            scope.phase("Preparing chart")
            chart = self._chart(estimates) if task.report.report_mode == "with-chart" else None
            labels = self._labels(estimates)
            stream = template.generate(
                report_name=task.experiment_name,
                seed=task.seed,
                estimates=estimates,
                series_labels=labels,
                plot_image=chart,
                timestamp=datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC"),
            )
            output = self._artifacts.resolve(task.experiment_name, task.report)
            self._publisher.publish(task.report, stream, output, progress=scope)
            if output not in self._paths:
                self._paths.append(output)

    @staticmethod
    def _chart(estimates: Sequence[PowerEstimate]) -> str:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        figure = Figure(figsize=(10, 5.3), facecolor="white")
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        groups: dict[tuple[str, str, str], list[PowerEstimate]] = {}
        labels = PowerReportStep._labels(estimates)
        for item in estimates:
            key = (
                item.series.scenario_name,
                item.series.criterion_spec.criterion_id,
                str(item.calibration.significance_level),
            )
            groups.setdefault(key, []).append(item)
        for key, values in groups.items():
            points = sorted(values, key=lambda item: item.series.calibration.sample_size)
            sizes = [item.series.calibration.sample_size for item in points]
            axes.plot(
                sizes,
                [item.power for item in points],
                marker="o",
                linewidth=1.8,
                label=f"{key[0]} / {labels[points[0].series]} · α={key[2]}",
            )
            axes.fill_between(sizes, [item.lower for item in points], [item.upper for item in points], alpha=0.12)
        axes.set_xlabel("Sample size")
        axes.set_ylabel("Rejection probability (power)")
        axes.set_ylim(-0.02, 1.02)
        axes.grid(True, color="#e2e8f0")
        axes.spines[["top", "right"]].set_visible(False)
        axes.legend(fontsize=7, loc="best")
        figure.tight_layout()
        with BytesIO() as output:
            figure.savefig(output, format="png", dpi=160)
            return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")

    @staticmethod
    def _labels(estimates: Sequence[PowerEstimate]) -> dict[PowerSeries, str]:
        variants: dict[tuple[str, str], set[str]] = {}
        for item in estimates:
            spec = item.series.criterion_spec
            variants.setdefault((item.series.scenario_name, spec.criterion_code), set()).add(spec.criterion_id)
        return {
            item.series: item.series.criterion_spec.criterion_code
            + (
                f" [{item.series.criterion_spec.criterion_id[-6:]}]"
                if len(variants[(item.series.scenario_name, item.series.criterion_spec.criterion_code)]) > 1
                else ""
            )
            for item in estimates
        }
