"""Validate complete timing series and aggregate them with bounded memory."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
from numba import jit
from numpy.typing import NDArray
from typing_extensions import override

from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.abstract_time_complexity_report_renderer import AbstractTimeComplexityReportRenderer
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.types.planning.experiment_task import ExperimentTask
from pysatl_experiment.types.planning.time_complexity_report_task import TimeComplexityReportTask
from pysatl_experiment.types.reporting.time_complexity_report_curve import TimeComplexityReportCurve


class TimeComplexityReportStep(AbstractReportStep):
    """Keep one aggregate per curve/size and one bounded set of seen sample indices."""

    def __init__(
        self,
        results: AbstractTimeComplexityResultDAO,
        renderer: AbstractTimeComplexityReportRenderer,
        *,
        label_resolver: CriterionLabelResolver | None = None,
        execution_id: int | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._results = results
        self._renderer = renderer
        self._labels = label_resolver if label_resolver is not None else CriterionLabelResolver()
        self._execution_id = execution_id
        self._paths: list[Path] = []

    @property
    @override
    def report_paths(self) -> tuple[Path, ...]:
        """Return successfully rendered reports without duplicate paths."""
        return tuple(self._paths)

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Require every planned sample/session/repeat before rendering a report."""
        if not isinstance(task, TimeComplexityReportTask):
            raise TypeError("Report step requires TimeComplexityReportTask")
        if task.read_batch_size <= 0:
            raise ValueError("read_batch_size must be positive")
        with self._progress.open("Report") as scope:
            scope.phase("Reading saved results")
            points: dict[TimeComplexityReportCurve, dict[int, float]] = {}
            variants: dict[str, dict[str, str]] = {}
            series_iter = iter(task.series)
            first = next(series_iter, None)
            single_scenario = first is not None and all(
                item.scenario_name == first.scenario_name for item in series_iter
            )
            for series in task.series:
                query = series.results
                samples = query.samples
                if samples.experiment_name != task.experiment_name:
                    raise ValueError("Report series belongs to another experiment")
                if samples.sample_size is None or samples.series_id is None or query.measurement_id is None:
                    raise ValueError("Report series must select an exact sample size, series, and protocol")
                if query.criterion_id != series.criterion_spec.criterion_id:
                    raise ValueError("Report criterion identity does not match its specification")
                curve = TimeComplexityReportCurve(
                    (series.scenario_name, samples.series_id, query.criterion_id, query.measurement_id),
                    f"{series.scenario_name}: {series.criterion.criterion_code} "
                    f"{series.criterion_spec.parameters_json} ({series.hypothesis})",
                    series.criterion.criterion_code
                    if single_scenario
                    else f"{series.scenario_name} / {series.criterion.criterion_code}",
                )
                variants.setdefault(curve.short_label, {})[query.criterion_id] = series.criterion_spec.parameters_json
                sizes = points.setdefault(curve, {})
                if samples.sample_size not in sizes:
                    sizes[samples.sample_size] = self._mean(task, query)
            labels = {name: self._labels.resolve(name, group) for name, group in variants.items()}
            curves = {
                replace(curve, short_label=labels[curve.short_label][curve.identity[2]]): tuple(sorted(values.items()))
                for curve, values in points.items()
            }
            scope.phase("Rendering report")
            path = self._renderer.render(task, curves, execution_id=self._execution_id)
            if path not in self._paths:
                self._paths.append(path)

    def _mean(self, task: TimeComplexityReportTask, query: TimeComplexityResultQuery) -> float:
        samples = query.samples
        if samples.sample_index_start is None or samples.sample_index_stop is None:
            raise ValueError("Report series requires a bounded sample interval")
        mean, count = 0.0, 0
        for run in range(task.measurement.process_runs):
            for repeat in range(task.measurement.repeats_per_sample):
                for start in range(samples.sample_index_start, samples.sample_index_stop, task.read_batch_size):
                    stop = min(start + task.read_batch_size, samples.sample_index_stop)
                    selected = replace(
                        query,
                        samples=replace(samples, sample_index_start=start, sample_index_stop=stop),
                        process_run=run,
                        repeat_index=repeat,
                    )
                    mean, count = self._aggregate_window(self._window(selected, task.read_batch_size), mean, count)
        if count == 0:
            raise ValueError("Cannot report an empty timing series")
        return mean

    @staticmethod
    def _aggregate_window(values: Sequence[float], mean: float, count: int) -> tuple[float, int]:
        # Small report windows cost less to aggregate without array conversion.
        if len(values) <= 16:
            for value in values:
                count += 1
                mean += (value - mean) / count
            return mean, count
        return TimeComplexityReportStep._update_mean(np.asarray(values, dtype=np.float64), mean, count)

    @staticmethod
    @jit(nopython=True, cache=True)
    def _update_mean(values: NDArray[np.float64], mean: float, count: int) -> tuple[float, int]:
        for value in values:
            count += 1
            mean += (value - mean) / count
        return mean, count

    def _window(self, query: TimeComplexityResultQuery, limit: int) -> list[float]:
        samples = query.samples
        if samples.sample_index_start is None or samples.sample_index_stop is None:
            raise ValueError("Report window requires bounded sample indices")
        expected = set(range(samples.sample_index_start, samples.sample_index_stop))
        values: list[float] = []
        cursor = None
        while True:
            batch = self._results.read_batch(query, cursor=cursor, limit=limit)
            for record in batch.items:
                key = record.key
                sample = key.sample_key
                if (
                    sample.experiment_name != samples.experiment_name
                    or sample.series_id != samples.series_id
                    or sample.sample_size != samples.sample_size
                    or sample.sample_index not in expected
                    or key.criterion_id != query.criterion_id
                    or key.measurement_id != query.measurement_id
                    or key.process_run != query.process_run
                    or key.repeat_index != query.repeat_index
                ):
                    raise ValueError("Unexpected or duplicate timing result in report")
                expected.remove(sample.sample_index)
                values.append(record.elapsed_ns / record.calls_count / 1_000_000_000)
            if batch.next_cursor is None:
                break
            cursor = batch.next_cursor
        if expected:
            raise ValueError("Incomplete timing series; report was not generated")
        return values
