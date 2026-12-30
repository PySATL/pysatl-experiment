"""Read and validate bounded intervals of generated observations."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal, TypeVar, cast, overload

from typing_extensions import override

from pysatl_experiment.exception.sample_interval_error import SampleIntervalError
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader


SampleT = TypeVar("SampleT", bound=GeneratedSample)


class GeneratedSampleReader(AbstractItemReader[SampleT]):
    """Stream one contiguous interval through read() or single-pass iteration.

    Both interfaces share the same position. With labelled=True the DAO returns
    complete labels. Each page is validated before any of its items are exposed.
    """

    @overload
    def __init__(
        self: GeneratedSampleReader[GeneratedSample],
        dao: AbstractGeneratedSampleDAO,
        query: GeneratedSampleQuery,
        limit: int,
        *,
        labelled: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self: GeneratedSampleReader[LabelledSample],
        dao: AbstractGeneratedSampleDAO,
        query: GeneratedSampleQuery,
        limit: int,
        *,
        labelled: Literal[True],
    ) -> None: ...

    def __init__(
        self, dao: AbstractGeneratedSampleDAO, query: GeneratedSampleQuery, limit: int, *, labelled: bool = False
    ) -> None:
        if query.series_id is None or query.sample_size is None:
            raise ValueError("Sample reads require an exact series and size")
        if query.sample_index_start is None or query.sample_index_stop is None:
            raise ValueError("Sample reads require bounded indices")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        self._iterator = cast(Iterator[SampleT], self._read(dao, query, limit, labelled))

    @override
    def read(self) -> SampleT | None:
        """Return one detached sample or None when the interval is exhausted."""
        return next(self._iterator, None)

    def __iter__(self) -> Iterator[SampleT]:
        """Continue from the current position without starting a new query."""
        return self._iterator

    @staticmethod
    def _read(
        dao: AbstractGeneratedSampleDAO, query: GeneratedSampleQuery, limit: int, labelled: bool
    ) -> Iterator[GeneratedSample]:
        expected, stop = query.sample_index_start, query.sample_index_stop
        if expected is None or stop is None:
            raise ValueError("Expected a bounded interval")
        if expected == stop:
            return
        read_page = dao.read_labelled_batch if labelled else dao.read_batch
        description = f"Incomplete series {query.series_id} for {query.experiment_name}, size {query.sample_size}"
        cursor = None
        while True:
            batch = read_page(query, cursor=cursor, limit=limit)
            for sample in batch.items:
                key = sample.key
                if (
                    key.experiment_name != query.experiment_name
                    or key.series_id != query.series_id
                    or key.sample_size != query.sample_size
                    or key.sample_index != expected
                    or expected >= stop
                ):
                    raise SampleIntervalError(f"{description}, expected index {expected}, got {key}")
                expected += 1
            if batch.next_cursor is None and expected != stop:
                raise SampleIntervalError(f"{description}, missing index {expected}")
            yield from batch.items
            if batch.next_cursor is None:
                return
            cursor = batch.next_cursor
