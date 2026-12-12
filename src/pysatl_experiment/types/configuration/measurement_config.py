"""Timing protocol settings without measurement implementation."""

from typing import Literal

from pydantic import model_validator

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import NonNegativeInt, PositiveInt


class MeasurementConfig(ConfigModel):
    """Describe warmup, repeated measurements, and process isolation."""

    operation: Literal["execute_statistic"] = "execute_statistic"
    mode: Literal["single_call", "calibrated_loop"]
    timer: Literal["perf_counter_ns"] = "perf_counter_ns"
    warmup_calls: NonNegativeInt = 5
    repeats_per_sample: PositiveInt = 5
    target_block_duration_ms: PositiveInt | None = None
    process_runs: PositiveInt = 1
    concurrent_measurements: PositiveInt = 1
    library_threads: PositiveInt = 1
    order_seed: NonNegativeInt = 0
    order_window_size: PositiveInt = 100
    calibration_max_calls: PositiveInt = 1_048_576
    calibration_max_attempts: PositiveInt = 21

    @model_validator(mode="after")
    def consistent_mode(self) -> "MeasurementConfig":
        """Require a calibration target only for block measurements."""
        if self.mode == "calibrated_loop" and self.target_block_duration_ms is None:
            raise ValueError("calibrated_loop requires target_block_duration_ms")
        if self.mode == "single_call" and self.target_block_duration_ms is not None:
            raise ValueError("single_call must not specify target_block_duration_ms")
        return self
