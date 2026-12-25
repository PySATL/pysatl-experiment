"""Publish efficiency estimates with the observations for each measure."""

import base64
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.efficiency.bahadur_report import bahadur_report
from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.service.reporting.jinja_report_publisher import JinjaReportPublisher
from pysatl_experiment.service.reporting.report_artifact_path_resolver import ReportArtifactPathResolver
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.efficiency_report_task import EfficiencyReportTask
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask
from pysatl_experiment.types.planning.experiment_task import ExperimentTask


class EfficiencyReportStep(AbstractReportStep):
    """Stream estimates from storage into the selected report template."""

    def __init__(
        self,
        results: AbstractEfficiencyResultDAO,
        converter: AbstractHTMLToPDFConverter,
        execution_id: int | None,
        *,
        label_resolver: CriterionLabelResolver | None = None,
    ) -> None:
        self._label_resolver = label_resolver
        self._results = results
        self._publisher = JinjaReportPublisher(converter)
        self._artifacts = ReportArtifactPathResolver(execution_id)
        self._paths: list[Path] = []

    @property
    @override
    def report_paths(self) -> tuple[Path, ...]:
        """Return published report files for this execution."""
        return tuple(self._paths)

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Publish the assigned report without consulting mutable power results."""
        if not isinstance(task, EfficiencyReportTask):
            raise TypeError("Efficiency reporting requires EfficiencyReportTask")
        template = self._publisher.template(task.report)
        output = self._artifacts.resolve(task.experiment_name, task.report)
        bahadur = None
        if task.estimates and isinstance(task.estimates[0], BahadurTask):
            bahadur = bahadur_report(task, self._results, self._label_resolver)
        stream = template.generate(report_name=task.experiment_name, estimates=self._estimates(task), bahadur=bahadur)
        self._publisher.publish(task.report, stream, output)
        self._paths.append(output)

    def _estimates(self, task: EfficiencyReportTask) -> Iterator[tuple[EfficiencyTask, EfficiencyEstimate, str | None]]:
        for item in task.estimates:
            estimate = self._results.read(task.experiment_name, item.result_id)
            if not isinstance(item, EfficiencyTask) or not isinstance(estimate, EfficiencyEstimate):
                raise ValueError(f"Missing saved efficiency estimate {item.result_id}")
            chart = self._chart(estimate) if task.report.report_mode == "with-chart" else None
            yield item, estimate, chart

    @staticmethod
    def _chart(estimate: EfficiencyEstimate) -> str:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        figure = Figure(figsize=(6, 3))
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        axes.plot([point.sample_size for point in estimate.points], [point.power for point in estimate.points], "o-")
        axes.set(xlabel="Sample size", ylabel="Empirical power", ylim=(0, 1))
        figure.tight_layout()
        with BytesIO() as output:
            figure.savefig(output, format="png", dpi=120)
            return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")
