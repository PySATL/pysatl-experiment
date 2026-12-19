"""Discover maximal missing index ranges with bounded checkpoint reads."""

from collections.abc import Callable, Iterator
from dataclasses import replace

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


class MissingRangePlanner:
    """Coalesce gaps across DAO windows without retaining the full population."""

    @staticmethod
    def plan(
        query: GeneratedSampleQuery,
        limit: int,
        reader: Callable[[GeneratedSampleQuery, str | None, int], DataBatch[int]],
        empty: bool,
    ) -> Iterator[GeneratedSampleQuery]:
        """Read bounded key pages and yield maximal half-open missing intervals."""
        if query.sample_index_start is None or query.sample_index_stop is None:
            raise ValueError("Planning requires exact index bounds")
        if empty:
            yield query
            return
        start = query.sample_index_start
        for lower in range(query.sample_index_start, query.sample_index_stop, limit):
            upper = min(lower + limit, query.sample_index_stop)
            window = replace(query, sample_index_start=lower, sample_index_stop=upper)
            present: set[int] = set()
            cursor = None
            while True:
                page = reader(window, cursor, limit)
                present.update(page.items)
                if page.next_cursor is None:
                    break
                cursor = page.next_cursor
            for index in sorted(present):
                if index < lower or index >= upper:
                    raise ValueError("Checkpoint index is outside the requested window")
                if start < index:
                    yield replace(query, sample_index_start=start, sample_index_stop=index)
                start = index + 1
        if start < query.sample_index_stop:
            yield replace(query, sample_index_start=start)
