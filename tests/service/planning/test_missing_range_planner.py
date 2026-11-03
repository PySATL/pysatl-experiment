"""Maximal missing intervals independent of window and pagination boundaries."""

from dataclasses import replace

import pytest

from pysatl_experiment.persistence.models import DataBatch
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.planning import MissingRangePlanner


@pytest.mark.parametrize("limit", [1, 3, 7, 100])
def test_gaps_cross_windows_and_paginated_present_keys(limit: int) -> None:
    query = GeneratedSampleQuery(experiment_name="test", sample_index_start=2, sample_index_stop=23)
    present = {6, 7, 8, 12, 13, 19}

    def read(window: GeneratedSampleQuery, cursor: str | None, page_limit: int) -> DataBatch[int]:
        assert window.sample_index_start is not None and window.sample_index_stop is not None
        assert window.sample_index_stop - window.sample_index_start <= limit
        selected = sorted(index for index in present if window.sample_index_start <= index < window.sample_index_stop)
        start = int(cursor) if cursor is not None else 0
        stop = start + min(page_limit, 2)
        return DataBatch(tuple(selected[start:stop]), str(stop) if stop < len(selected) else None)

    gaps = list(MissingRangePlanner.plan(query, limit, read, False))
    assert gaps == [
        replace(query, sample_index_start=start, sample_index_stop=stop)
        for start, stop in [(2, 6), (9, 12), (14, 19), (20, 23)]
    ]
