"""Validate failure policy inputs before creating storage or worker resources."""

import pytest
from pydantic import ValidationError

from pysatl_experiment.types import TaskFailurePolicy
from pysatl_experiment.types.configuration import CriticalValueExecutionConfig, GenerationConfig, PowerExecutionConfig


@pytest.mark.parametrize("model", [GenerationConfig, PowerExecutionConfig, CriticalValueExecutionConfig])
@pytest.mark.parametrize("threshold", [-0.1, 1.01, True, "0.5"])
def test_invalid_failure_threshold_is_rejected(
    model: type[GenerationConfig | PowerExecutionConfig | CriticalValueExecutionConfig], threshold: float | str
) -> None:
    data = (
        {"seed": 1, "samples_count": 2, "sample_sizes": [8]}
        if model is GenerationConfig
        else {"significance_levels": [0.05]}
    )
    assert model.model_validate(data).failure_policy is TaskFailurePolicy.FAIL_FAST
    with pytest.raises(ValidationError, match="failure_threshold"):
        model.model_validate({**data, "failure_threshold": threshold})
