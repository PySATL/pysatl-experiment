"""Sample validation, ownership, equality, and process serialization."""

import pickle
from dataclasses import FrozenInstanceError
from typing import cast

import numpy as np
import pytest
from numpy.typing import NDArray

from pysatl_experiment.types import Sample


def test_size_is_derived_from_observations() -> None:
    sample = Sample(np.array([0.5, 1.5, 2.5]))
    assert sample.size == 3
    assert sample.values.dtype == np.dtype(np.float64)
    np.testing.assert_array_equal(sample.values, [0.5, 1.5, 2.5])


def test_empty_sample_is_supported() -> None:
    sample = Sample(np.array([], dtype=np.float64))
    assert sample.size == 0
    assert sample.values.shape == (0,)


@pytest.mark.parametrize(
    "values",
    [
        np.array(1.0),
        np.array([[1.0, 2.0]]),
        np.array([float("nan")]),
        np.array([float("inf")]),
        np.array([float("-inf")]),
    ],
)
def test_invalid_shape_and_nonfinite_values_are_rejected(values: NDArray[np.float64]) -> None:
    with pytest.raises(ValueError):
        Sample(values)


@pytest.mark.parametrize("dtype", ["int64", "float32", "bool", "complex128", "U1", "O"])
def test_non_float64_arrays_are_rejected(dtype: str) -> None:
    values = cast(NDArray[np.float64], np.array([1, 2], dtype=dtype))
    with pytest.raises(ValueError, match="float64"):
        Sample(values)


def test_nonarray_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="NumPy array"):
        Sample(cast(NDArray[np.float64], (1.0, 2.0)))


def test_source_mutation_does_not_change_sample() -> None:
    source = np.array([1.0, 2.0, 3.0, 4.0])
    sample = Sample(source[::2])
    source[:] = 0.0
    np.testing.assert_array_equal(sample.values, [1.0, 3.0])
    assert not np.shares_memory(sample.values, source)


def test_sample_cannot_modify_shared_observations() -> None:
    sample = Sample(np.array([1.0, 2.0]))
    with pytest.raises(ValueError, match="read-only"):
        sample.values[0] = 9.0
    with pytest.raises(ValueError):
        sample.values.setflags(write=True)
    np.testing.assert_array_equal(sample.values, [1.0, 2.0])


def test_source_remains_writable_and_consumers_can_copy() -> None:
    source = np.array([1.0, 2.0])
    sample = Sample(source)
    assert source.flags.writeable
    working_values = sample.values.copy()
    working_values.sort()
    working_values[0] = 10.0
    np.testing.assert_array_equal(sample.values, [1.0, 2.0])


def test_values_cannot_be_reassigned() -> None:
    sample = Sample(np.array([1.0]))
    with pytest.raises(FrozenInstanceError):
        sample.values = np.array([2.0])  # type: ignore[misc]


def test_equality_compares_values_and_size() -> None:
    sample = Sample(np.array([1.0, 2.0]))
    assert sample == Sample(np.array([1.0, 2.0]))
    assert sample != Sample(np.array([1.0, 3.0]))
    assert sample != Sample(np.array([1.0]))
    assert sample != 1


@pytest.mark.parametrize("protocol", [4, 5])
def test_serialization_preserves_values_and_read_only_storage(protocol: int) -> None:
    sample = Sample(np.array([1.0, 2.0]))
    # The payload is produced locally by this test, not from an external source.
    restored = pickle.loads(pickle.dumps(sample, protocol=protocol))  # noqa: S301
    assert isinstance(restored, Sample)
    assert restored == sample
    assert restored.size == 2
    assert not np.shares_memory(restored.values, sample.values)
    with pytest.raises(ValueError):
        restored.values.setflags(write=True)
