"""Regression checks for Bahadur label grouping and publication."""

from pathlib import Path
from unittest.mock import call, create_autospec, patch

import pytest
from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.efficiency.bahadur_report import bahadur_report
from pysatl_experiment.service.efficiency.efficiency_report_step import EfficiencyReportStep
from pysatl_experiment.service.reporting import Xhtml2PDFConverter
from pysatl_experiment.types.configuration.report_config import ReportConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.efficiency_report_task import EfficiencyReportTask
from pysatl_experiment.types.planning.p_value_task import PValueTask


def _fit(code: str, result_id: str, parameters: str = "{}") -> BahadurTask:
    spec = ResolvedCriterionSpec("backend", "normal", code, "impl", "1", parameters)
    null = ResolvedGeneratorSpec("backend", "normal", "gen", "1", (("mean", 0.0),))
    alternative = ResolvedGeneratorSpec("backend", "normal", "gen", "1", (("mean", 1.0),))
    point = PValueTask("exp", result_id, spec, null, alternative, 10, 100, 42, "right")
    return BahadurTask("exp", result_id, "shift", (point,))


def _estimate(rho: float) -> BahadurEstimate:
    return BahadurEstimate(rho, 0.01, (rho - 0.02, rho + 0.02), "linear", (PValuePoint(10, 100, 1.0, 5, "right"),))


@pytest.mark.parametrize("size", [32, 256])
def test_code_comparisons_grow_linearly(tmp_path: Path, size: int) -> None:
    comparisons = 0

    class CountedCode(str):
        __hash__ = str.__hash__

        @override
        def __eq__(self, other: object) -> bool:
            nonlocal comparisons
            comparisons += 1
            return super().__eq__(other)

    report = ReportConfig(template_path=tmp_path / "unused.html", results_path=tmp_path, report_mode="without-chart")
    fits = tuple(_fit(CountedCode("RJ"), str(i), f'{{"index":{i}}}') for i in range(size))
    dao = create_autospec(AbstractEfficiencyResultDAO, instance=True)
    dao.read.return_value = _estimate(0.1)
    data = bahadur_report(EfficiencyReportTask("exp", report, fits), dao)
    assert comparisons <= 4 * size
    assert dao.read.call_args_list == [call("exp", str(i)) for i in range(size)]
    assert data["rows"] == [(f"RJ (index={i})", dao.read.return_value) for i in range(size)]


def test_table_and_legend_preserve_variant_order_and_estimates(tmp_path: Path) -> None:
    from matplotlib.axes import Axes

    template = Path(__file__).resolve().parents[3] / "resources/report_templates/efficiency_template.html"
    report = ReportConfig(template_path=template, results_path=tmp_path)
    fits = (_fit("RJ", "a", '{"weighted":true}'), _fit("SW", "b"), _fit("RJ", "c", '{"weighted":false}'))
    dao = create_autospec(AbstractEfficiencyResultDAO, instance=True)
    dao.read.side_effect = [_estimate(0.1), _estimate(0.2), _estimate(0.3)]
    step = EfficiencyReportStep(dao, Xhtml2PDFConverter(), 1)
    with patch.object(Axes, "legend", autospec=True) as legend:
        step.execute(EfficiencyReportTask("exp", report, fits))

    expected = ["RJ (weighted=true)", "SW", "RJ (weighted=false)"]
    assert legend.call_args.args[0].get_legend_handles_labels()[1] == expected
    html = step.report_paths[0].read_text(encoding="utf-8")
    rows = html.split("<tbody>")[1].split("</tbody>")[0].split("<tr>")[1:]
    for i, (row, label) in enumerate(zip(rows, expected, strict=True), 1):
        assert f"<td>{label}</td>" in row
        assert f"<td>0.{i}</td>" in row
