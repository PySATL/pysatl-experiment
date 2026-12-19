"""Batch sizes and timing protocol for the computation step."""

from pysatl_experiment.types.configuration.config_model import ConfigModel
from pysatl_experiment.types.configuration.constraints import PositiveInt
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig


class TimeComplexityExecutionConfig(ConfigModel):
    """Separate sample read batches from result write batches."""

    measurement: MeasurementConfig
    read_batch_size: PositiveInt = 10
    write_batch_size: PositiveInt = 100
