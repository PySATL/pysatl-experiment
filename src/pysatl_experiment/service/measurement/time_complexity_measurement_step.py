"""Execute prepared timing assignments with parent-owned persistence."""

from collections.abc import Sequence
from contextlib import closing

from typing_extensions import override

from pysatl_experiment.parallel.buffered_saver import BufferedSaver
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_measurement_session import AbstractMeasurementSession
from pysatl_experiment.service.measurement.measurement_sample_reader import MeasurementSampleReader
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.time_complexity_measurement_task import TimeComplexityMeasurementTask


class TimeComplexityMeasurementStep(AbstractExperimentStep):
    """Stream results into bounded atomic batches; never flush remainder on failure."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        results: AbstractTimeComplexityResultDAO,
        session: AbstractMeasurementSession,
        *,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._samples = samples
        self._results = results
        self._session = session

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Validate and execute one logical process repetition in a fresh session."""
        if not isinstance(task, TimeComplexityMeasurementTask):
            raise TypeError("Measurement step requires TimeComplexityMeasurementTask")
        self._validate(task)
        if not task.assignments:
            return
        reader = MeasurementSampleReader(self._samples, task)
        total = 0
        for assignment in task.assignments:
            start = assignment.results.samples.sample_index_start
            stop = assignment.results.samples.sample_index_stop
            if start is None or stop is None:
                raise ValueError("Measurement requires bounded sample indices")
            total += stop - start
        with self._progress.open("Measurements", total=total, unit="blocks") as scope:

            def write(items: Sequence[TimeComplexityResult]) -> None:
                self._results.write_batch(items)
                scope.persisted(len(items))

            saver = BufferedSaver(write, task.write_batch_size)
            scope.phase("Measuring")
            with closing(reader), closing(self._session.iterate_results(reader, task.measurement)) as results:
                for result in results:
                    scope.advance()
                    saver.add(result)
            scope.phase("Final save")
            saver.flush()

    @staticmethod
    def _validate(task: TimeComplexityMeasurementTask) -> None:
        if task.measurement.concurrent_measurements != 1:
            raise ValueError("Concurrent measurements are not implemented; use concurrent_measurements=1")
        for name, value, minimum in (
            ("read_batch_size", task.read_batch_size, 1),
            ("write_batch_size", task.write_batch_size, 1),
            ("process_run", task.process_run, 0),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if task.process_run >= task.measurement.process_runs:
            raise ValueError("process_run exceeds the configured session count")
        for assignment in task.assignments:
            query = assignment.results
            samples = query.samples
            if samples.series_id is None or samples.sample_size is None:
                raise ValueError("Measurement assignment requires an exact series and sample size")
            if samples.sample_index_start is None or samples.sample_index_stop is None:
                raise ValueError("Measurement assignment requires a bounded sample interval")
            if query.criterion_id != assignment.criterion_spec.criterion_id:
                raise ValueError("Measurement criterion identity does not match its specification")
            if query.process_run != task.process_run or query.measurement_id is None:
                raise ValueError("Measurement assignment has an invalid session or protocol identity")
            if query.repeat_index is None or query.repeat_index >= task.measurement.repeats_per_sample:
                raise ValueError("Measurement assignment has an invalid repeat index")
