"""Validate foreign generator outputs and explicit RNG forwarding."""

from typing import cast
from unittest.mock import create_autospec

import numpy as np
import pytest
from numpy.typing import ArrayLike
from pysatl_criterion.generator.model import AbstractRVSGenerator

from pysatl_experiment.exception import SampleGenerationError
from pysatl_experiment.service.generation import PysatlSampleGenerator


@pytest.mark.parametrize(
    "output",
    [np.array([1.0]), np.array([[1.0, 2.0]]), np.array([np.nan, 1.0]), [True, False], ["1", "2"], [1j, 2j]],
)
def test_invalid_outputs_are_rejected(output: ArrayLike) -> None:
    native = create_autospec(AbstractRVSGenerator, instance=True)
    native.generate.return_value = output
    with pytest.raises(SampleGenerationError):
        PysatlSampleGenerator(native).generate(2, np.random.default_rng(42))


def test_numeric_output_is_wrapped_and_rng_is_forwarded_without_global_reseeding() -> None:
    native = create_autospec(AbstractRVSGenerator, instance=True)
    raw = np.array([1, 2], dtype=np.int64)
    native.generate.return_value = raw
    random_state = np.random.Generator(np.random.PCG64(42))
    sample = PysatlSampleGenerator(native).generate(2, random_state)
    native.generate.assert_called_once_with(2, random_state=random_state)
    assert sample.values.dtype == np.float64
    raw[:] = 0
    np.testing.assert_array_equal(sample.values, [1.0, 2.0])


@pytest.mark.parametrize("size", [0, -1, True, 1.5])
def test_invalid_size_is_rejected_before_calling_library(size: int | float) -> None:
    native = create_autospec(AbstractRVSGenerator, instance=True)
    with pytest.raises(ValueError, match="size"):
        PysatlSampleGenerator(native).generate(cast(int, size), np.random.default_rng(42))
    native.generate.assert_not_called()
