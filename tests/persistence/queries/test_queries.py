"""Tests for explicit experiment scoping and query boundaries."""

import pytest

from pysatl_experiment.persistence.queries import (
    GeneratedSampleDeleteScope,
    GeneratedSampleQuery,
    TimeComplexityResultDeleteScope,
    TimeComplexityResultQuery,
)


@pytest.mark.parametrize("name", ["", " "])
def test_queries_require_an_experiment(name: str) -> None:
    with pytest.raises(ValueError, match="experiment_name"):
        GeneratedSampleQuery(experiment_name=name)


@pytest.mark.parametrize("start,stop", [(-1, 5), (0, -1), (5, 4), (True, 5), (0, False)])
def test_invalid_ranges_are_rejected(start: int, stop: int) -> None:
    with pytest.raises(ValueError):
        GeneratedSampleQuery(experiment_name="experiment-a", sample_index_start=start, sample_index_stop=stop)


@pytest.mark.parametrize("start,stop", [(None, None), (0, None), (None, 0), (0, 0), (2, 5)])
def test_open_and_empty_ranges_are_preserved(start: int | None, stop: int | None) -> None:
    query = GeneratedSampleQuery(experiment_name="experiment-a", sample_index_start=start, sample_index_stop=stop)
    assert (query.sample_index_start, query.sample_index_stop) == (start, stop)


def test_explicit_deletion_scopes_preserve_exact_selection() -> None:
    samples = GeneratedSampleQuery(
        experiment_name="experiment-a",
        series_id="normal-seed-42",
        sample_size=32,
        sample_index_start=0,
        sample_index_stop=10,
    )
    results = TimeComplexityResultQuery(samples=samples, criterion_id="sw", measurement_id="protocol", process_run=0)
    assert GeneratedSampleDeleteScope(samples).query == samples
    assert TimeComplexityResultDeleteScope(results).query.samples == samples
    assert results.repeat_index is None


def test_whole_experiment_scope_is_explicit() -> None:
    samples = GeneratedSampleQuery(experiment_name="experiment-a")
    scope = TimeComplexityResultDeleteScope(TimeComplexityResultQuery(samples=samples))
    assert scope.query.samples.experiment_name == "experiment-a"
    assert scope.query.criterion_id is None
    assert scope.query.measurement_id is None


@pytest.mark.parametrize("index", [-1, True])
def test_query_rejects_invalid_process_session(index: int) -> None:
    with pytest.raises(ValueError, match="process_run"):
        TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="experiment-a"), process_run=index)


@pytest.mark.parametrize("index", [-1, True])
def test_query_rejects_invalid_repeat(index: int) -> None:
    with pytest.raises(ValueError, match="repeat_index"):
        TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="experiment-a"), repeat_index=index)


@pytest.mark.parametrize("name", ["", " "])
def test_query_rejects_empty_timing_identifiers(name: str) -> None:
    samples = GeneratedSampleQuery(experiment_name="experiment-a")
    with pytest.raises(ValueError, match="criterion_id"):
        TimeComplexityResultQuery(samples=samples, criterion_id=name)
    with pytest.raises(ValueError, match="measurement_id"):
        TimeComplexityResultQuery(samples=samples, measurement_id=name)


def test_query_preserves_all_filters_and_zero_indices() -> None:
    samples = GeneratedSampleQuery(
        experiment_name="experiment-a",
        series_id="series",
        sample_size=32,
        sample_index_start=2,
        sample_index_stop=5,
    )
    query = TimeComplexityResultQuery(
        samples=samples,
        criterion_id="criterion",
        measurement_id="protocol",
        process_run=0,
        repeat_index=0,
    )
    assert query.samples is samples
    assert (query.criterion_id, query.measurement_id, query.process_run, query.repeat_index) == (
        "criterion",
        "protocol",
        0,
        0,
    )


def test_label_filter_is_explicit_and_cannot_be_ignored_by_timing_queries() -> None:
    with pytest.raises(ValueError, match="labelled_only"):
        GeneratedSampleQuery(experiment_name="experiment-a", labelled_only=1)  # type: ignore[arg-type]
    samples = GeneratedSampleQuery(experiment_name="experiment-a", labelled_only=True)
    with pytest.raises(ValueError, match="labelled_only"):
        TimeComplexityResultQuery(samples=samples)
