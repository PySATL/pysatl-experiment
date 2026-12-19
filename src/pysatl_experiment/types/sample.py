"""Numeric observations independent of generation, storage, and experiments."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from typing_extensions import override


@dataclass(frozen=True, eq=False)
class Sample:
    """Own a finite, one-dimensional float64 sample with read-only observations.

    Construction copies the input into an immutable buffer, so changing the
    original array cannot change the sample. Consumers requiring writable data
    must explicitly copy values. Empty one-dimensional arrays are permitted;
    operations and persistence may impose stricter size requirements.
    """

    values: NDArray[np.float64]

    def __post_init__(self) -> None:
        """Validate observations and detach them from mutable input storage."""
        if not isinstance(self.values, np.ndarray) or self.values.dtype != np.dtype(np.float64):
            raise ValueError("Sample values must be a float64 NumPy array")
        if self.values.ndim != 1:
            raise ValueError("Sample values must be one-dimensional")
        values = np.frombuffer(self.values.tobytes(order="C"), dtype=np.float64)
        if not np.isfinite(values).all():
            raise ValueError("Sample values must be finite")
        object.__setattr__(self, "values", values)

    @property
    def size(self) -> int:
        """Return the number of observations without storing a duplicate dimension."""
        return self.values.size

    @override
    def __eq__(self, other: object) -> bool:
        """Compare observations by value instead of NumPy's elementwise equality."""
        if not isinstance(other, Sample):
            return NotImplemented
        return bool(np.array_equal(self.values, other.values))

    @override
    def __reduce__(self) -> tuple[type[Sample], tuple[NDArray[np.float64]]]:
        """Restore validation and immutable storage after process serialization."""
        return type(self), (self.values,)
