"""Validation and identity tests for detached persistence models."""

from dataclasses import FrozenInstanceError, replace

import numpy as np
import pytest

from pysatl_experiment.persistence.models import (
    DataBatch,
    GeneratedSample,
    GeneratedSampleKey,
    TimeComplexityResult,
    TimeComplexityResultKey,
)
from pysatl_experiment.types import Sample


@pytest.fixture
def sample_key() -> GeneratedSampleKey:
    return GeneratedSampleKey("experiment-a", "normal-seed-42", 2, 0)


@pytest.fixture
def result_key(sample_key: GeneratedSampleKey) -> TimeComplexityResultKey:
    return TimeComplexityResultKey(sample_key, "sw-normal-default", "single-call-protocol", 0, 0)


def test_sample_identity_separates_experiments_series_sizes_and_indices(sample_key: GeneratedSampleKey) -> None:
    keys = {
        sample_key,
        replace(sample_key, experiment_name="experiment-b"),
        replace(sample_key, series_id="normal-seed-43"),
        replace(sample_key, sample_size=3),
        replace(sample_key, sample_index=1),
    }
    assert len(keys) == 5


def test_timing_identity_separates_protocols_criteria_sessions_and_repeats(
    result_key: TimeComplexityResultKey,
) -> None:
    keys = {
        result_key,
        replace(result_key, sample_key=replace(result_key.sample_key, sample_index=1)),
        replace(result_key, criterion_id="sw-normal-alternative"),
        replace(result_key, measurement_id="calibrated-loop-protocol"),
        replace(result_key, process_run=1),
        replace(result_key, repeat_index=1),
    }
    assert len(keys) == 6


@pytest.mark.parametrize("name", ["", " "])
def test_empty_experiment_identifiers_are_rejected(name: str) -> None:
    with pytest.raises(ValueError, match="experiment_name"):
        GeneratedSampleKey(name, "series", 2, 0)


@pytest.mark.parametrize("size,index", [(0, 0), (2, -1), (True, 0), (2, False)])
def test_invalid_sample_dimensions_are_rejected(size: int, index: int) -> None:
    with pytest.raises(ValueError):
        GeneratedSampleKey("experiment", "series", size, index)


def test_sample_length_must_match_storage_key(sample_key: GeneratedSampleKey) -> None:
    with pytest.raises(ValueError, match="sample_size"):
        GeneratedSample(sample_key, Sample(np.array([1.0])))


def test_sample_is_detached_and_immutable(sample_key: GeneratedSampleKey) -> None:
    observations = Sample(np.array([0.5, 1.5]))
    sample = GeneratedSample(sample_key, observations)
    assert sample.sample is observations
    with pytest.raises(FrozenInstanceError):
        sample.sample = Sample(np.array([2.0, 3.0]))  # type: ignore[misc]


def test_generated_samples_compare_by_key_and_observations(sample_key: GeneratedSampleKey) -> None:
    first = GeneratedSample(sample_key, Sample(np.array([0.5, 1.5])))
    assert first == GeneratedSample(sample_key, Sample(np.array([0.5, 1.5])))
    assert first != GeneratedSample(sample_key, Sample(np.array([2.0, 3.0])))
    assert first != GeneratedSample(replace(sample_key, sample_index=1), first.sample)


@pytest.mark.parametrize("elapsed,calls", [(0, 1), (125, 1), (100_000_001, 1234)])
def test_timing_preserves_raw_block_duration_and_call_count(
    result_key: TimeComplexityResultKey, elapsed: int, calls: int
) -> None:
    result = TimeComplexityResult(result_key, elapsed, calls)
    assert (result.elapsed_ns, result.calls_count) == (elapsed, calls)


@pytest.mark.parametrize("elapsed,calls", [(-1, 1), (1, 0), (True, 1), (1, False)])
def test_invalid_timings_are_rejected(result_key: TimeComplexityResultKey, elapsed: int, calls: int) -> None:
    with pytest.raises(ValueError):
        TimeComplexityResult(result_key, elapsed, calls)


@pytest.mark.parametrize("process_run,repeat_index", [(-1, 0), (0, -1), (True, 0), (0, False)])
def test_invalid_measurement_indices_are_rejected(
    sample_key: GeneratedSampleKey, process_run: int, repeat_index: int
) -> None:
    with pytest.raises(ValueError):
        TimeComplexityResultKey(sample_key, "criterion", "protocol", process_run, repeat_index)


def test_batches_distinguish_continuation_from_completion(sample_key: GeneratedSampleKey) -> None:
    assert DataBatch((sample_key,), "opaque-cursor").next_cursor == "opaque-cursor"
    assert DataBatch((sample_key,)).next_cursor is None
    assert DataBatch[GeneratedSampleKey](()).next_cursor is None


@pytest.mark.parametrize("cursor", ["", " ", "nonterminal"])
def test_empty_batches_cannot_request_continuation(cursor: str) -> None:
    with pytest.raises(ValueError):
        DataBatch[GeneratedSampleKey]((), cursor)


def test_timing_equality_detects_both_duration_and_call_count(result_key: TimeComplexityResultKey) -> None:
    result = TimeComplexityResult(result_key, elapsed_ns=100, calls_count=2)
    assert result == TimeComplexityResult(result_key, elapsed_ns=100, calls_count=2)
    assert result != replace(result, elapsed_ns=101)
    assert result != replace(result, calls_count=3)
    with pytest.raises(FrozenInstanceError):
        result.elapsed_ns = 200  # type: ignore[misc]


@pytest.mark.parametrize("name", ["", " "])
def test_timing_key_rejects_empty_criterion_and_measurement_ids(sample_key: GeneratedSampleKey, name: str) -> None:
    with pytest.raises(ValueError, match="criterion_id"):
        TimeComplexityResultKey(sample_key, name, "protocol", 0, 0)
    with pytest.raises(ValueError, match="measurement_id"):
        TimeComplexityResultKey(sample_key, "criterion", name, 0, 0)
