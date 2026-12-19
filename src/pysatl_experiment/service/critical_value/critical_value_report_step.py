"""PDF reporting from referenced immutable library calculations."""

import base64
from collections.abc import Sequence
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from typing_extensions import override

from pysatl_experiment.persistence.abstract_critical_value_reference_dao import AbstractCriticalValueReferenceDAO
from pysatl_experiment.service.abstract_critical_value_service import AbstractCriticalValueService
from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.critical_value.critical_value_result_reader import CriticalValueResultReader
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.reporting.jinja_report_publisher import JinjaReportPublisher
from pysatl_experiment.service.reporting.report_artifact_path_resolver import ReportArtifactPathResolver
from pysatl_experiment.types.critical_value.critical_value_estimate import CriticalValueEstimate
from pysatl_experiment.types.critical_value.critical_value_series import CriticalValueSeries
from pysatl_experiment.types.planning.critical_value_report_task import CriticalValueReportTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class CriticalValueReportStep(AbstractReportStep):
    """Render a selected HTML template and keep only the configured final artifact."""

    def __init__(
        self,
        references: AbstractCriticalValueReferenceDAO,
        calculations: AbstractCriticalValueService,
        converter: AbstractHTMLToPDFConverter,
        *,
        execution_id: int | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._reader = CriticalValueResultReader(references, calculations)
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
        if not isinstance(task, CriticalValueReportTask):
            raise TypeError("Critical-value reporting requires CriticalValueReportTask")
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
    def _chart(estimates: Sequence[CriticalValueEstimate]) -> str:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        figure = Figure(figsize=(10, 5.3), facecolor="white")
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        groups: dict[tuple[str, str, str, str], list[tuple[int, float]]] = {}
        display: dict[tuple[str, str, str, str], str] = {}
        labels = CriticalValueReportStep._labels(estimates)
        for item in estimates:
            for side, bound in (("lower", item.lower), ("upper", item.upper)):
                if bound is not None:
                    key = (
                        item.series.scenario_name,
                        item.series.criterion_spec.criterion_id,
                        str(item.significance_level),
                        side,
                    )
                    display[key] = f"{key[0]} / {labels[item.series]} · α={key[2]} · {key[3]}"
                    groups.setdefault(key, []).append((item.series.calibration.sample_size, bound))
        for key, values in groups.items():
            points = sorted(values)
            axes.plot(
                [size for size, _ in points],
                [value for _, value in points],
                marker="o",
                linewidth=1.8,
                label=display[key],
            )
        axes.set_xlabel("Sample size")
        axes.set_ylabel("Empirical critical value")
        axes.grid(True, color="#e2e8f0")
        axes.spines[["top", "right"]].set_visible(False)
        axes.legend(fontsize=7, loc="best")
        figure.tight_layout()
        with BytesIO() as output:
            figure.savefig(output, format="png", dpi=160)
            return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")

    @staticmethod
    def _labels(estimates: Sequence[CriticalValueEstimate]) -> dict[CriticalValueSeries, str]:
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
