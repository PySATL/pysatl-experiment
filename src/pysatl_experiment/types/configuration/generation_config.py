"""Settings for generating independent benchmark samples."""

from pydantic import Field, field_validator

from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import NonNegativeInt, PositiveInt


class GenerationConfig(ConfigModel):
    """Specify reproducible sample generation without creating samples."""

    seed: NonNegativeInt
    samples_count: PositiveInt
    sample_sizes: list[PositiveInt] = Field(min_length=1)
    write_batch_size: PositiveInt = 1000
    parallel_workers: PositiveInt = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01

    @field_validator("sample_sizes")
    @classmethod
    def unique_sizes(cls, values: list[int]) -> list[int]:
        """Reject repeated sizes without changing the configured order."""
        if len(values) != len(set(values)):
            raise ValueError("Sample sizes must be unique")
        return values
