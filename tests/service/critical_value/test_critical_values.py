"""Library calculation delegation, immutable ownership links, and historical reporting."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from pysatl_experiment.factory import PysatlCriterionFactory
from pysatl_experiment.persistence import AbstractCriticalValueReferenceDAO
from pysatl_experiment.persistence.models import CriticalValueResultReference
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.abstract_critical_value_service import AbstractCriticalValueService
from pysatl_experiment.service.critical_value import CriticalValueCalculationService, CriticalValueResultReader
from pysatl_experiment.types.configuration import CriterionConfig, ReportConfig
from pysatl_experiment.types.critical_value import CalibrationIdentity, CriticalValueEstimate, CriticalValueSeries
from pysatl_experiment.types.planning import CriticalValueReportTask, CriticalValueTask
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


@pytest.fixture
def task() -> CriticalValueTask:
    spec = PysatlCriterionFactory().resolve("normal", CriterionConfig(criterion_code="SW"))
    query = GeneratedSampleQuery(
        experiment_name="experiment", series_id="series", sample_size=8, sample_index_start=0, sample_index_stop=4
    )
    series = CriticalValueSeries("normal", query, spec, CalibrationIdentity("SW", (), "{}", 8, "left"))
    return CriticalValueTask((series,), (Decimal("0.25"), Decimal("0.1")), 2, 20)


@pytest.fixture
def references() -> MagicMock:
    records: dict[tuple[str, str], CriticalValueResultReference] = {}
    dao = create_autospec(AbstractCriticalValueReferenceDAO, instance=True)

    def read(experiment: str, work_id: str) -> CriticalValueResultReference | None:
        return records.get((experiment, work_id))

    def write(items: list[CriticalValueResultReference]) -> None:
        for item in items:
            records[(item.experiment_name, item.work_id)] = item

    dao.read.side_effect, dao.write_batch.side_effect = read, write
    return dao


def test_calculation_delegates_all_missing_levels_once_and_reuses_saved_references(
    task: CriticalValueTask,
    references: MagicMock,
) -> None:
    backend = create_autospec(AbstractCriticalValueService, instance=True)
    backend.calculate.return_value = "saved-library-result"
    task = replace(task, failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=0.25)
    operation = CriticalValueCalculationService(backend, references)
    operation.execute(task)
    backend.calculate.assert_called_once_with(
        task.series[0],
        task.significance_levels,
        read_batch_size=2,
        maximum=20,
        write_batch_size=100,
        parallel_workers=1,
        failure_policy=TaskFailurePolicy.ISOLATE,
        failure_threshold=0.25,
    )
    assert references.write_batch.call_args.args[0] == [
        CriticalValueResultReference(
            "experiment", CriticalValueResultReference.key_for(task.series[0], level), "saved-library-result"
        )
        for level in task.significance_levels
    ]
    operation.execute(task)
    backend.calculate.assert_called_once()
    assert backend.read.call_count == 2
    extended = replace(task, significance_levels=(*task.significance_levels, Decimal("0.05")))
    operation.execute(extended)
    backend.calculate.assert_called_with(
        task.series[0],
        (Decimal("0.05"),),
        read_batch_size=2,
        maximum=20,
        write_batch_size=100,
        parallel_workers=1,
        failure_policy=TaskFailurePolicy.ISOLATE,
        failure_threshold=0.25,
    )


def test_failed_library_calculation_does_not_save_references(task: CriticalValueTask, references: MagicMock) -> None:
    backend = create_autospec(AbstractCriticalValueService, instance=True)
    backend.calculate.side_effect = RuntimeError("library calculation failed")
    with pytest.raises(RuntimeError, match="library calculation failed"):
        CriticalValueCalculationService(backend, references).execute(task)
    references.write_batch.assert_not_called()


def test_missing_archived_result_is_not_silently_replaced(task: CriticalValueTask, references: MagicMock) -> None:
    backend = create_autospec(AbstractCriticalValueService, instance=True)
    backend.calculate.return_value = "saved"
    service = CriticalValueCalculationService(backend, references)
    service.execute(task)
    backend.calculate.reset_mock()
    backend.read.side_effect = ValueError("Missing saved library calculation")
    with pytest.raises(ValueError, match="Missing saved library"):
        service.execute(task)
    backend.calculate.assert_not_called()


def test_report_uses_actual_archived_source_even_when_it_is_larger_than_local_request(
    task: CriticalValueTask,
    references: MagicMock,
    tmp_path: Path,
) -> None:
    series = task.series[0]
    references.write_batch(
        [
            CriticalValueResultReference(
                "experiment", CriticalValueResultReference.key_for(series, Decimal("0.25")), "saved"
            )
        ]
    )
    backend = create_autospec(AbstractCriticalValueService, instance=True)
    estimate = CriticalValueEstimate(series, 15, Decimal("0.25"), 0.75, None, "actual-source", "saved")
    backend.read.return_value = estimate
    reader = CriticalValueResultReader(references, backend)
    assignment = CriticalValueReportTask(
        "experiment",
        ReportConfig(template_path=tmp_path / "report.html", results_path=tmp_path),
        task.series,
        (Decimal("0.25"),),
    )
    assert list(reader.iterate(assignment)) == [estimate]
    backend.read.assert_called_once_with("saved", series, Decimal("0.25"))
    backend.calculate.assert_not_called()
    with pytest.raises(ValueError, match="Missing saved critical-value reference"):
        reader.read(series, Decimal("0.01"))


def test_reference_identity_separates_populations_levels_and_criterion_revisions(task: CriticalValueTask) -> None:
    series = task.series[0]
    key = CriticalValueResultReference.key_for(series, Decimal("0.25"))
    assert key == CriticalValueResultReference.key_for(series, Decimal("0.2500"))
    assert key != CriticalValueResultReference.key_for(series, Decimal("0.1"))
    extended = replace(series, samples=replace(series.samples, sample_index_stop=5))
    revised = replace(series, criterion_spec=replace(series.criterion_spec, implementation_revision="new"))
    assert key != CriticalValueResultReference.key_for(extended, Decimal("0.25"))
    assert key != CriticalValueResultReference.key_for(revised, Decimal("0.25"))
