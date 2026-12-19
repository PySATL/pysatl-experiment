"""Bounded sample loading and grouping of missing measurement repeats."""

import json
from collections.abc import Generator, Iterator
from contextlib import closing
from dataclasses import asdict, replace
from itertools import chain, islice
from random import Random

from typing_extensions import override

from pysatl_experiment.exception.measurement_error import MeasurementError
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader
from pysatl_experiment.service.measurement.measurement_repeat_range_index import MeasurementRepeatRangeIndex
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.measurement.statistic_measurement_work import StatisticMeasurementWork
from pysatl_experiment.types.planning.time_complexity_measurement_assignment import TimeComplexityMeasurementAssignment
from pysatl_experiment.types.planning.time_complexity_measurement_task import TimeComplexityMeasurementTask


class MeasurementSampleReader(AbstractItemReader[StatisticMeasurementWork]):
    """Read each sample once per criterion group, combining requested repeats.

    Assignments are metadata already owned by the plan. Numeric arrays are held
    only for one DAO page plus one shuffle window. Missing samples fail explicitly.
    """

    def __init__(self, samples: AbstractGeneratedSampleDAO, task: TimeComplexityMeasurementTask) -> None:
        self._samples = samples
        self._task = task
        self._iterator = self._ordered()

    @override
    def read(self) -> StatisticMeasurementWork | None:
        """Return the next work item or None when all requested work is exhausted."""
        return next(self._iterator, None)

    def _ordered(self) -> Generator[StatisticMeasurementWork, None, None]:
        rng = Random(  # noqa: S311 - deterministic measurement ordering
            f"{self._task.measurement.order_seed}:{self._task.process_run}:window-v1"
        )
        with closing(self._work()) as source:
            while window := list(islice(source, self._task.measurement.order_window_size)):
                rng.shuffle(window)
                yield from window

    @staticmethod
    def _group_key(assignment: TimeComplexityMeasurementAssignment) -> str:
        query = assignment.results
        base = replace(query.samples, sample_index_start=None, sample_index_stop=None)
        if query.measurement_id is None:
            raise ValueError("Measurement assignments require measurement_id")
        return json.dumps([asdict(base), asdict(assignment.criterion_spec), query.measurement_id], sort_keys=True)

    def _work(self) -> Generator[StatisticMeasurementWork, None, None]:
        groups: dict[str, list[TimeComplexityMeasurementAssignment]] = {}
        for assignment in self._task.assignments:
            groups.setdefault(self._group_key(assignment), []).append(assignment)
        for members in groups.values():
            group = iter(members)
            first = next(group)
            query = first.results
            base = replace(query.samples, sample_index_start=None, sample_index_stop=None)
            if query.measurement_id is None:
                raise ValueError("Measurement assignments require measurement_id")
            with (
                MeasurementRepeatRangeIndex(chain((first,), group)) as index,
                closing(index.iterate_ranges()) as ranges,
            ):
                for lower, upper, repeats in ranges:
                    for start in range(lower, upper, self._task.read_batch_size):
                        stop = min(start + self._task.read_batch_size, upper)
                        selection = replace(base, sample_index_start=start, sample_index_stop=stop)
                        yield from self._window(selection, first.criterion_spec, query.measurement_id, repeats)

    def close(self) -> None:
        """Release assignment snapshots when a measurement session stops early."""
        self._iterator.close()

    def _window(
        self,
        selection: GeneratedSampleQuery,
        spec: ResolvedCriterionSpec,
        measurement_id: str,
        repeats: tuple[int, ...],
    ) -> Iterator[StatisticMeasurementWork]:
        if selection.sample_index_start is None or selection.sample_index_stop is None:
            raise ValueError("Expected a bounded sample window")
        expected = set(range(selection.sample_index_start, selection.sample_index_stop))
        cursor = None
        while True:
            batch = self._samples.read_batch(selection, cursor=cursor, limit=self._task.read_batch_size)
            for sample in batch.items:
                key = sample.key
                if (
                    key.experiment_name != selection.experiment_name
                    or key.series_id != selection.series_id
                    or key.sample_size != selection.sample_size
                    or key.sample_index not in expected
                ):
                    raise MeasurementError("Sample DAO returned an unexpected or duplicate sample")
                expected.remove(key.sample_index)
                yield StatisticMeasurementWork(sample, spec, measurement_id, self._task.process_run, repeats)
            if batch.next_cursor is None:
                break
            cursor = batch.next_cursor
        if expected:
            raise MeasurementError(f"Missing planned samples in {selection}: {sorted(expected)}")
