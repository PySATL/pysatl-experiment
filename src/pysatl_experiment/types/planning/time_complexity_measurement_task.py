"""Measurement work grouped into an independent process session."""

from collections.abc import Sequence
from dataclasses import dataclass

from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.time_complexity_measurement_assignment import TimeComplexityMeasurementAssignment


@dataclass(frozen=True)
class TimeComplexityMeasurementTask(ExperimentTask):
    """Execute missing assignments within one logical process session.

    The measurement step owns session startup, sample ordering, warmup,
    calibration, and bounded processing. Sessions are ordered by the planner.
    process_run is logical: recovery may measure missing blocks in a new process.
    """

    process_run: int
    measurement: MeasurementConfig
    assignments: Sequence[TimeComplexityMeasurementAssignment]
    read_batch_size: int
    write_batch_size: int
