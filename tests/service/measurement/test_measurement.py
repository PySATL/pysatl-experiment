"""Protocol behavior with deterministic clocks and isolated processes."""

import os
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import replace
from multiprocessing import active_children
from unittest.mock import create_autospec

import numpy as np
import pytest

from pysatl_experiment.exception import MeasurementError
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO, AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models import DataBatch, GeneratedSample, GeneratedSampleKey, TimeComplexityResult
from pysatl_experiment.persistence.queries import GeneratedSampleQuery, TimeComplexityResultQuery
from pysatl_experiment.service.batch import IterableItemReader
from pysatl_experiment.service.measurement import (
    MeasurementRepeatRangeIndex,
    MeasurementSampleReader,
    ProcessMeasurementSession,
    StatisticMeasurementProcessor,
    TimeComplexityMeasurementStep,
)
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import CriterionConfig, MeasurementConfig
from pysatl_experiment.types.measurement import StatisticMeasurementWork
from pysatl_experiment.types.planning import TimeComplexityMeasurementAssignment, TimeComplexityMeasurementTask

from .support import CountingFactory, LinearTimer, ProcessIdTimer


@pytest.fixture
def work() -> StatisticMeasurementWork:
    spec = CountingFactory().resolve("normal", CriterionConfig(criterion_code="test"))
    sample = GeneratedSample(GeneratedSampleKey("experiment", "series", 2, 0), Sample(np.array([1.0, 2.0])))
    return StatisticMeasurementWork(sample, spec, "protocol", 0, (0, 2))


def make_task(work: StatisticMeasurementWork, *, stop: int = 1) -> TimeComplexityMeasurementTask:
    assignments = tuple(
        TimeComplexityMeasurementAssignment(
            TimeComplexityResultQuery(
                samples=GeneratedSampleQuery(
                    experiment_name="experiment",
                    series_id="series",
                    sample_size=2,
                    sample_index_start=0,
                    sample_index_stop=stop,
                ),
                criterion_id=work.criterion_spec.criterion_id,
                measurement_id="protocol",
                process_run=0,
                repeat_index=repeat,
            ),
            work.criterion_spec,
        )
        for repeat in work.repeats
    )
    return TimeComplexityMeasurementTask(
        0, MeasurementConfig(mode="single_call", repeats_per_sample=3, library_threads=2), assignments, 2, 2
    )


def test_single_call_warmup_and_requested_repeats(work: StatisticMeasurementWork) -> None:
    factory = CountingFactory()
    timer = LinearTimer()
    config = MeasurementConfig(mode="single_call", warmup_calls=3)
    processor = StatisticMeasurementProcessor(factory, timer, config)
    results = list(processor.process(work))
    assert timer.blocks == [1, 1]
    assert factory.created[0].calls == 5
    assert [result.key.repeat_index for result in results] == [0, 2]
    assert all((result.calls_count, result.elapsed_ns) == (1, 400_000) for result in results)
    list(processor.process(work))
    assert len(factory.created) == 2
    assert factory.created[1].calls == 5


def test_calibration_is_excluded_and_repeats_share_call_count(work: StatisticMeasurementWork) -> None:
    factory = CountingFactory()
    timer = LinearTimer()
    config = MeasurementConfig(mode="calibrated_loop", warmup_calls=2, target_block_duration_ms=1)
    results = list(StatisticMeasurementProcessor(factory, timer, config).process(work))
    assert timer.blocks == [1, 2, 4, 4, 4]
    assert factory.created[0].calls == 17
    assert [(result.elapsed_ns, result.calls_count) for result in results] == [(1_600_000, 4)] * 2


@pytest.mark.parametrize("max_calls,max_attempts", [(2, 21), (100, 2)])
def test_calibration_failure_is_bounded(work: StatisticMeasurementWork, max_calls: int, max_attempts: int) -> None:
    config = MeasurementConfig(
        mode="calibrated_loop",
        target_block_duration_ms=1,
        calibration_max_calls=max_calls,
        calibration_max_attempts=max_attempts,
    )
    timer = LinearTimer(per_call=0)
    with pytest.raises(MeasurementError, match="Calibration"):
        list(StatisticMeasurementProcessor(CountingFactory(), timer, config).process(work))
    assert len(timer.blocks) <= max_attempts
    assert max(timer.blocks) <= max_calls


def test_process_is_fresh_and_environment_is_restored(work: StatisticMeasurementWork) -> None:
    session = ProcessMeasurementSession(CountingFactory(), ProcessIdTimer())
    config = MeasurementConfig(mode="single_call", library_threads=2)
    previous = os.environ.get("OPENBLAS_NUM_THREADS")
    initial_children = {process.pid for process in active_children()}
    pids = []
    for _ in range(2):
        results = list(session.iterate_results(IterableItemReader(iter([work])), config))
        assert len(results) == 2
        pids.append(results[0].elapsed_ns)
        assert results[0].elapsed_ns == results[1].elapsed_ns != os.getpid()
    assert pids[0] != pids[1]
    assert os.environ.get("OPENBLAS_NUM_THREADS") == previous
    assert {process.pid for process in active_children()} == initial_children


@pytest.mark.parametrize("failure", ["raise", "crash"])
def test_worker_failure_releases_process(work: StatisticMeasurementWork, failure: str) -> None:
    initial_children = {process.pid for process in active_children()}
    session = ProcessMeasurementSession(CountingFactory(failure), LinearTimer())
    with pytest.raises(MeasurementError):
        list(session.iterate_results(IterableItemReader(iter([work])), MeasurementConfig(mode="single_call")))
    assert {process.pid for process in active_children()} == initial_children


def test_closing_partial_results_terminates_session(work: StatisticMeasurementWork) -> None:
    initial_children = {process.pid for process in active_children()}
    session = ProcessMeasurementSession(CountingFactory(), LinearTimer())
    with closing(
        session.iterate_results(IterableItemReader(iter([work])), MeasurementConfig(mode="single_call"))
    ) as stream:
        assert next(stream).key.repeat_index == 0
    assert {process.pid for process in active_children()} == initial_children


def test_reader_groups_repeats_and_reports_missing_samples(work: StatisticMeasurementWork) -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    dao.read_batch.return_value = DataBatch((work.sample,))
    reader = MeasurementSampleReader(dao, make_task(work))
    assert reader.read() == work
    assert reader.read() is None
    assert dao.read_batch.call_count == 1
    reader = MeasurementSampleReader(dao, make_task(work, stop=2))
    with pytest.raises(MeasurementError, match="Missing planned samples"):
        while reader.read() is not None:
            pass


def test_writer_failure_preserves_prior_batch_and_stops_session(work: StatisticMeasurementWork) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    samples.read_batch.return_value = DataBatch((work.sample,))
    results.write_batch.side_effect = [None, RuntimeError("write failure")]
    task = replace(make_task(work), write_batch_size=1)
    initial_children = {process.pid for process in active_children()}
    step = TimeComplexityMeasurementStep(samples, results, ProcessMeasurementSession(CountingFactory(), LinearTimer()))
    with pytest.raises(RuntimeError, match="write failure"):
        step.execute(task)
    assert results.write_batch.call_count == 2
    assert {process.pid for process in active_children()} == initial_children


def test_step_rejects_mismatched_identity_and_concurrency_before_reads(work: StatisticMeasurementWork) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    step = TimeComplexityMeasurementStep(samples, results, ProcessMeasurementSession(CountingFactory(), LinearTimer()))
    task = make_task(work)
    bad = replace(task.assignments[0], results=replace(task.assignments[0].results, criterion_id="different"))
    with pytest.raises(ValueError, match="identity"):
        step.execute(replace(task, assignments=(bad,)))
    with pytest.raises(ValueError, match="Concurrent"):
        step.execute(replace(task, measurement=MeasurementConfig(mode="single_call", concurrent_measurements=2)))
    samples.read_batch.assert_not_called()
    results.write_batch.assert_not_called()


def test_reader_order_is_reproducible_across_dao_page_sizes(work: StatisticMeasurementWork) -> None:
    samples = [replace(work.sample, key=replace(work.sample.key, sample_index=index)) for index in range(6)]
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)

    def page(query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100) -> DataBatch[GeneratedSample]:
        assert query.sample_index_start is not None and query.sample_index_stop is not None
        assert query.sample_index_stop - query.sample_index_start <= limit
        return DataBatch(
            tuple(
                sample
                for sample in samples
                if query.sample_index_start <= sample.key.sample_index < query.sample_index_stop
            )
        )

    dao.read_batch.side_effect = page
    task = make_task(work, stop=6)
    task = replace(task, measurement=task.measurement.model_copy(update={"order_window_size": 3}))
    orders = []
    for page_size in (1, 2, 5):
        reader = MeasurementSampleReader(dao, replace(task, read_batch_size=page_size))
        order = []
        while (item := reader.read()) is not None:
            order.append(item.sample.key.sample_index)
            assert item.repeats == (0, 2)
        orders.append(order)
    assert orders[0] == orders[1] == orders[2]
    assert set(orders[0][:3]) == {0, 1, 2}
    assert set(orders[0][3:]) == {3, 4, 5}


def test_missing_sample_does_not_flush_unfinished_result_batch(work: StatisticMeasurementWork) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    samples.read_batch.return_value = DataBatch((work.sample,))
    task = make_task(work, stop=2)
    task = replace(task, write_batch_size=3, measurement=task.measurement.model_copy(update={"order_window_size": 1}))
    step = TimeComplexityMeasurementStep(samples, results, ProcessMeasurementSession(CountingFactory(), LinearTimer()))
    with pytest.raises(MeasurementError, match="Missing planned samples"):
        step.execute(task)
    results.write_batch.assert_not_called()


@pytest.mark.parametrize("page_size", [1, 2, 5])
def test_reader_handles_overlapping_adjacent_and_disjoint_repeat_ranges(
    work: StatisticMeasurementWork, page_size: int
) -> None:
    task = make_task(work)
    template = task.assignments[0]
    intervals = [(0, 4, 0), (2, 6, 0), (6, 7, 0), (1, 3, 2), (9, 11, 2), (4, 4, 1)]
    assignments = tuple(
        replace(
            template,
            results=replace(
                template.results,
                samples=replace(template.results.samples, sample_index_start=start, sample_index_stop=stop),
                repeat_index=repeat,
            ),
        )
        for start, stop, repeat in reversed(intervals)
    )
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)

    def page(query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100) -> DataBatch[GeneratedSample]:
        assert query.sample_index_start is not None and query.sample_index_stop is not None
        index = int(cursor) if cursor is not None else query.sample_index_start
        stop = min(index + 1, query.sample_index_stop)
        return DataBatch(
            tuple(replace(work.sample, key=replace(work.sample.key, sample_index=i)) for i in range(index, stop)),
            str(stop) if stop < query.sample_index_stop else None,
        )

    dao.read_batch.side_effect = page
    reader = MeasurementSampleReader(dao, replace(task, assignments=assignments, read_batch_size=page_size))
    actual: dict[int, tuple[int, ...]] = {}
    while (item := reader.read()) is not None:
        index = item.sample.key.sample_index
        assert index not in actual
        actual[index] = item.repeats
    assert actual == {
        index: tuple(sorted({repeat for start, stop, repeat in intervals if start <= index < stop}))
        for index in [*range(7), 9, 10]
    }


def test_repeat_index_coalesces_large_metadata_without_expanding_samples(work: StatisticMeasurementWork) -> None:
    template = make_task(work).assignments[0]
    visited = 0
    count, width = 20_000, 1_000_000

    def assignments() -> Iterator[TimeComplexityMeasurementAssignment]:
        nonlocal visited
        for index in range(count):
            visited += 1
            yield replace(
                template,
                results=replace(
                    template.results,
                    samples=replace(
                        template.results.samples,
                        sample_index_start=index * width,
                        sample_index_stop=(index + 1) * width,
                    ),
                ),
            )

    index = MeasurementRepeatRangeIndex(assignments())
    assert visited == count
    assert list(index.iterate_ranges()) == [(0, count * width, (0,))]
    assert list(index.iterate_ranges()) == [(0, count * width, (0,))]
    assert visited == count


@pytest.mark.parametrize("write_batch_size", [1, 2, 3])
def test_progress_counts_received_blocks_and_only_committed_batches(
    work: StatisticMeasurementWork,
    write_batch_size: int,
) -> None:
    from pysatl_experiment.service import AbstractMeasurementSession
    from pysatl_experiment.service.progress import AbstractProgressObserver, AbstractProgressScope

    observer = create_autospec(AbstractProgressObserver, instance=True)
    scope = create_autospec(AbstractProgressScope, instance=True)
    observer.open.return_value.__enter__.return_value = scope
    session = create_autospec(AbstractMeasurementSession, instance=True)
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    blocks = list(
        StatisticMeasurementProcessor(CountingFactory(), LinearTimer(), MeasurementConfig(mode="single_call")).process(
            work
        )
    )
    events: list[tuple[str, int]] = []

    def received(count: int = 1) -> None:
        events.append(("received", count))

    def committed(items: Sequence[TimeComplexityResult]) -> None:
        events.append(("commit", len(items)))

    def persisted(count: int = 1) -> None:
        events.append(("persisted", count))

    def stream() -> Iterator[TimeComplexityResult]:
        yield from blocks

    scope.advance.side_effect = received
    scope.persisted.side_effect = persisted
    results.write_batch.side_effect = committed
    session.iterate_results.return_value = stream()
    task = replace(make_task(work), write_batch_size=write_batch_size)
    TimeComplexityMeasurementStep(samples, results, session, progress=observer).execute(task)
    observer.open.assert_called_once_with("Measurements", total=2, unit="blocks")
    if write_batch_size == 1:
        assert events == [("received", 1), ("commit", 1), ("persisted", 1)] * 2
    else:
        assert events == [("received", 1), ("received", 1), ("commit", 2), ("persisted", 2)]


def test_failed_measurement_write_does_not_report_persistence(work: StatisticMeasurementWork) -> None:
    from pysatl_experiment.service import AbstractMeasurementSession
    from pysatl_experiment.service.progress import AbstractProgressObserver, AbstractProgressScope

    observer = create_autospec(AbstractProgressObserver, instance=True)
    scope = create_autospec(AbstractProgressScope, instance=True)
    observer.open.return_value.__enter__.return_value = scope
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    results.write_batch.side_effect = RuntimeError("commit failed")
    session = create_autospec(AbstractMeasurementSession, instance=True)

    def stream() -> Iterator[TimeComplexityResult]:
        yield from StatisticMeasurementProcessor(
            CountingFactory(), LinearTimer(), MeasurementConfig(mode="single_call")
        ).process(work)

    session.iterate_results.return_value = stream()
    with pytest.raises(RuntimeError, match="commit failed"):
        TimeComplexityMeasurementStep(samples, results, session, progress=observer).execute(make_task(work))
    assert scope.advance.call_count == 2
    scope.persisted.assert_not_called()
    assert observer.open.return_value.__exit__.call_args.args[0] is RuntimeError
