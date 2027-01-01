"""Property-based ownership and equality checks for numeric samples."""

import numpy as np
from hypothesis import given, settings
from hypothesis.extra import numpy as numpy_strategies
from numpy.typing import NDArray

from pysatl_experiment.types import Sample


@given(
    values=numpy_strategies.arrays(
        dtype=np.float64,
        shape=numpy_strategies.array_shapes(min_dims=1, max_dims=1, min_side=0, max_side=32),
        elements=numpy_strategies.from_dtype(np.dtype(np.float64), allow_nan=False, allow_infinity=False),
    )
)
@settings(max_examples=50, deadline=None)
def test_sample_owns_finite_read_only_copy(values: NDArray[np.float64]) -> None:
    """Arbitrary valid inputs retain values without sharing mutable storage."""
    original = values.copy()
    sample = Sample(values)
    assert sample.size == original.size
    assert sample == Sample(original)
    assert sample.values.dtype == np.dtype(np.float64)
    assert not sample.values.flags.writeable
    assert not np.shares_memory(sample.values, values)
    if values.size:
        values[0] = 0.0 if original[0] != 0.0 else 1.0
    np.testing.assert_array_equal(sample.values, original)
