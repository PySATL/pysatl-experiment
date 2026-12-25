"""Exercise the built-in timing table independently of chart and database reads."""

from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest
from typing_extensions import override

from pysatl_experiment.service.reporting import JinjaReportPublisher
from pysatl_experiment.types.configuration import MeasurementConfig, ReportConfig
from pysatl_experiment.types.reporting import TimeComplexityReportCurve


def _render(curves: Mapping[TimeComplexityReportCurve, tuple[tuple[int, float], ...]], sizes: range) -> str:
    path = Path(__file__).resolve().parents[3] / "resources/report_templates/tc_template.html"
    template = JinjaReportPublisher().template(ReportConfig(template_path=path, results_path=path.parent))
    return template.render(
        report_name="Timing",
        report_data=curves,
        sizes=sizes,
        measurement=MeasurementConfig(mode="single_call"),
        timestamp="test",
        scenarios=("normal",),
        sample_counts=(10,),
        plot_image=None,
    )


@pytest.mark.parametrize("size", [16, 256])
def test_table_reads_each_point_once_per_row(size: int) -> None:
    class CountingPoints(tuple[tuple[int, float], ...]):
        reads = 0

        @override
        def __iter__(self) -> Iterator[tuple[int, float]]:
            for point in super().__iter__():
                self.reads += 1
                yield point

    sizes = range(1, size + 1)
    dense = CountingPoints((n, 0.002) for n in sizes)
    sparse = CountingPoints((n, 0.003) for n in sizes[::2])
    curves = {
        TimeComplexityReportCurve(("normal", "series", "SW", "protocol"), "SW"): dense,
        TimeComplexityReportCurve(("normal", "series", "AD", "protocol"), "AD"): sparse,
    }
    html = _render(curves, sizes)
    assert dense.reads == len(dense)
    assert sparse.reads == len(sparse)
    assert html.count("2.000 ms") == len(dense)
    assert html.count("3.000 ms") == len(sparse)


def test_table_aligns_sparse_rows_and_distinguishes_missing_from_zero() -> None:
    first = TimeComplexityReportCurve(("normal", "series", "a", "protocol"), "full", "RJ (weighted=true)")
    second = TimeComplexityReportCurve(("normal", "series", "b", "protocol"), "RJ (weighted=false)")
    curves = {
        first: ((30, 0.001), (10, 0.0)),
        second: ((20, 0.000025), (30, 0.002125)),
    }
    html = _render(curves, range(10, 31, 10))
    table = html.split('<table class="data"', 1)[1].split("</table>", 1)[0]
    cells = [cell.split("</td>", 1)[0].strip() for cell in table.split("<td>")[1:]]
    assert cells == ["0.00 µs", "—", "1.000 ms", "—", "25.00 µs", "2.125 ms"]
    assert table.index("RJ (weighted=true)") < table.index("RJ (weighted=false)")
