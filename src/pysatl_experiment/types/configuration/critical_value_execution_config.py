"""Execution limits for empirical critical-value experiments."""

from decimal import Decimal

from pydantic import Field, field_validator

from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import PositiveInt


class CriticalValueExecutionConfig(ConfigModel):
    """Bound processing and mandatory publication to the library's whole-array store."""

    significance_levels: list[Decimal] = Field(min_length=1)
    read_batch_size: PositiveInt = 100
    write_batch_size: PositiveInt = 100
    parallel_workers: PositiveInt = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01
    catalog_max_statistics: PositiveInt = 100_000

    @field_validator("significance_levels")
    @classmethod
    def valid_levels(cls, values: list[Decimal]) -> list[Decimal]:
        """Match library precision while retaining exact significance-level identities."""
        for level in values:
            if not level.is_finite() or not 0 < level < 1 or level != level.quantize(Decimal("0.0000000001")):
                raise ValueError("Significance levels must be in (0, 1) with at most 10 decimal places")
        if len(set(values)) != len(values):
            raise ValueError("Significance levels must be unique")
        return values
