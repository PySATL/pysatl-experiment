"""Execution and calibration quality requirements for power experiments."""

from decimal import Decimal

from pydantic import Field, field_validator

from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import PositiveInt
from pysatl_experiment.types.configuration.critical_value_execution_config import CriticalValueExecutionConfig


class PowerExecutionConfig(ConfigModel):
    """Use an existing null calibration and bound both processing and catalog reads."""

    significance_levels: list[Decimal] = Field(min_length=1)
    read_batch_size: PositiveInt = 100
    write_batch_size: PositiveInt = 100
    parallel_workers: PositiveInt = 1
    failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST
    failure_threshold: float = 0.01
    calibration_min_samples: PositiveInt = 1000
    catalog_max_statistics: PositiveInt = 100_000

    @field_validator("significance_levels")
    @classmethod
    def valid_levels(cls, values: list[Decimal]) -> list[Decimal]:
        """Preserve the shared catalog's significance-level precision."""
        return CriticalValueExecutionConfig.valid_levels(values)
