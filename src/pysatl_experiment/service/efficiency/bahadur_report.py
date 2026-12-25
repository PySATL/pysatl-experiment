"""Render a table and a shared finite-sample plot from stored Bahadur results."""

import base64
import math
from io import BytesIO

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.efficiency_report_task import EfficiencyReportTask


def _describe(spec: ResolvedGeneratorSpec) -> str:
    parameters = ", ".join(f"{key}={value:g}" for key, value in spec.parameters)
    return f"{spec.distribution_type}({parameters})"


def _chart(rows: list[tuple[str, BahadurEstimate]]) -> str:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(7, 3.8))
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    for i, (name, estimate) in enumerate(rows):
        sizes = [p.sample_size for p in estimate.points]
        values = [-2 * math.log(p.p_value) / p.sample_size if p.p_value else math.nan for p in estimate.points]
        axes.plot(sizes, values, marker=("o", "s", "^", "D")[i % 4], label=name)
    axes.set(xlabel="Sample size n", ylabel=r"$-2\ln p_n/n$")
    axes.grid(alpha=0.25)
    axes.legend()
    figure.tight_layout()
    with BytesIO() as output:
        figure.savefig(output, format="png", dpi=125)
        return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def bahadur_report(
    task: EfficiencyReportTask,
    results: AbstractEfficiencyResultDAO,
    label_resolver: CriterionLabelResolver | None = None,
) -> dict[str, object]:
    """Collect compact series only, never raw samples or null statistics."""
    rows: list[tuple[str, BahadurEstimate]] = []
    first = task.estimates[0]
    if not isinstance(first, BahadurTask):
        raise TypeError("Expected a Bahadur task")
    selector = first.points[0]
    resolver = label_resolver if label_resolver is not None else CriterionLabelResolver()
    labels = resolver.resolve_many(item.points[0].criterion for item in task.estimates if isinstance(item, BahadurTask))
    for item in task.estimates:
        estimate = results.read(task.experiment_name, item.result_id)
        if not isinstance(item, BahadurTask) or not isinstance(estimate, BahadurEstimate):
            raise ValueError(f"Missing Bahadur result {item.result_id}")
        spec = item.points[0].criterion
        rows.append((labels[spec.criterion_id], estimate))
    return {
        "hypothesis": _describe(selector.hypothesis),
        "alternative": _describe(selector.distribution),
        "count": selector.samples_count,
        "rows": rows,
        "chart": _chart(rows) if task.report.report_mode == "with-chart" else None,
        "has_zero_slope": any(estimate.rho == 0 for _, estimate in rows),
        "has_zero": any(p.p_value == 0 for _, estimate in rows for p in estimate.points),
    }
