"""Resolve and durably freeze critical areas before power calculations."""

from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.service.abstract_calibration_resolver import AbstractCalibrationResolver
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.power_task import PowerTask


class PowerCalibrationService:
    """Reuse saved snapshots even when the shared catalog has changed or disappeared."""

    def __init__(
        self,
        results: AbstractPowerResultDAO,
        resolver: AbstractCalibrationResolver,
        *,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._results = results
        self._resolver = resolver

    def execute(self, task: PowerTask) -> None:
        """Save each small snapshot independently so interrupted resolution can resume."""
        if not isinstance(task, PowerTask):
            raise TypeError("Power calibration requires PowerTask")
        with self._progress.open(
            "Calibration", total=len(task.series) * len(task.significance_levels), unit="calibrations"
        ) as scope:
            for series in task.series:
                experiment = series.samples.experiment_name
                for alpha in task.significance_levels:
                    key = PowerCalibration.key_for(series.calibration, alpha)
                    calibration = self._results.read_calibration(experiment, key)
                    missing = calibration is None
                    scope.phase("Resolving calibration")
                    if calibration is None:
                        calibration = self._resolver.resolve(
                            series.criterion_spec,
                            series.calibration,
                            alpha,
                            minimum=task.calibration_min_samples,
                            maximum=task.catalog_max_statistics,
                            null_generator=series.null_generator,
                        )
                        if calibration.identity != series.calibration or calibration.significance_level != alpha:
                            raise ValueError("Catalog returned a mismatched calibration")
                        scope.advance()
                        self._results.write_calibrations(experiment, [calibration])
                        scope.persisted()
                    if not task.calibration_min_samples <= calibration.source_count <= task.catalog_max_statistics:
                        raise ValueError("Frozen calibration does not satisfy source limits; use overwrite")
                    if not missing:
                        scope.advance()
