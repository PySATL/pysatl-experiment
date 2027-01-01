"""Property and metamorphic checks for checkpoint-independent gap planning."""

from collections.abc import Callable
from dataclasses import replace
from itertools import groupby

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pysatl_experiment.persistence.models import DataBatch
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.planning import MissingRangePlanner


RangeCase = tuple[GeneratedSampleQuery, frozenset[int], int, int]
Reader = Callable[[GeneratedSampleQuery, str | None, int], DataBatch[int]]


@st.composite
def range_case(draw: st.DrawFn) -> RangeCase:
    """Generate arbitrary checkpoints and independent window/page sizes."""
    start = draw(st.integers(min_value=0, max_value=30))
    stop = draw(st.integers(min_value=start + 1, max_value=start + 50))
    present = frozenset(draw(st.lists(st.integers(min_value=start, max_value=stop - 1), unique=True)))
    query = GeneratedSampleQuery(experiment_name="experiment", sample_index_start=start, sample_index_stop=stop)
    return query, present, draw(st.integers(min_value=1, max_value=9)), draw(st.integers(min_value=1, max_value=7))


def expected_gaps(query: GeneratedSampleQuery, present: frozenset[int]) -> list[GeneratedSampleQuery]:
    """Compute reference gaps from the mathematical complement, not pagination."""
    assert query.sample_index_start is not None and query.sample_index_stop is not None
    missing = [index for index in range(query.sample_index_start, query.sample_index_stop) if index not in present]
    gaps = []
    for _, group in groupby(enumerate(missing), lambda pair: pair[1] - pair[0]):
        indices = [index for _, index in group]
        gaps.append(replace(query, sample_index_start=indices[0], sample_index_stop=indices[-1] + 1))
    return gaps


def planned_gaps(
    query: GeneratedSampleQuery, present: frozenset[int], limit: int, page_size: int
) -> list[GeneratedSampleQuery]:
    """Plan gaps through a deterministic paginated checkpoint reader."""

    def read(window: GeneratedSampleQuery, cursor: str | None, page_limit: int) -> DataBatch[int]:
        assert window.sample_index_start is not None and window.sample_index_stop is not None
        selected = sorted(index for index in present if window.sample_index_start <= index < window.sample_index_stop)
        offset = int(cursor) if cursor is not None else 0
        items = tuple(selected[offset : offset + page_limit])
        next_offset = offset + page_limit
        assert page_limit == limit
        return DataBatch(items, str(next_offset) if next_offset < len(selected) else None)

    return list(MissingRangePlanner.plan(query, limit, read, False))


@given(case=range_case())
@settings(max_examples=60, deadline=None)
def test_missing_ranges_match_reference_complement(case: RangeCase) -> None:
    """Any valid checkpoint set produces the same maximal half-open gaps."""
    query, present, limit, page_size = case
    assert planned_gaps(query, present, limit, page_size) == expected_gaps(query, present)


def test_missing_ranges_are_invariant_to_window_and_page_sizes() -> None:
    """Changing physical read boundaries never changes the logical plan."""
    query = GeneratedSampleQuery(experiment_name="experiment", sample_index_start=2, sample_index_stop=24)
    present = frozenset({3, 4, 8, 13, 14, 20})
    expected = expected_gaps(query, present)
    for limit in (1, 2, 5, 22):
        for page_size in (1, 2, 4):
            assert planned_gaps(query, present, limit, page_size) == expected


def test_missing_range_validation_and_empty_storage() -> None:
    """Unbounded plans and foreign checkpoints fail before producing results."""
    unbounded = GeneratedSampleQuery(experiment_name="experiment")

    def fail_read(_window: GeneratedSampleQuery, _cursor: str | None, _limit: int) -> DataBatch[int]:
        pytest.fail("Reader must not be called")
        raise AssertionError

    with pytest.raises(ValueError, match="exact index bounds"):
        list(MissingRangePlanner.plan(unbounded, 1, fail_read, False))
    query = GeneratedSampleQuery(experiment_name="experiment", sample_index_start=3, sample_index_stop=8)
    assert list(MissingRangePlanner.plan(query, 2, fail_read, True)) == [query]

    def foreign_checkpoint(_window: GeneratedSampleQuery, _cursor: str | None, _limit: int) -> DataBatch[int]:
        return DataBatch((8,))

    with pytest.raises(ValueError, match="outside the requested window"):
        list(MissingRangePlanner.plan(query, 2, foreign_checkpoint, False))
