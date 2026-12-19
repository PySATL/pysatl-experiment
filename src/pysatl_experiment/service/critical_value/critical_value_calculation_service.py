"""Persist experiment ownership of library-calculated critical-value results."""

from pysatl_experiment.persistence.abstract_critical_value_reference_dao import AbstractCriticalValueReferenceDAO
from pysatl_experiment.persistence.models.critical_value_result_reference import CriticalValueResultReference
from pysatl_experiment.service.abstract_critical_value_service import AbstractCriticalValueService
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.types.planning.critical_value_task import CriticalValueTask


class CriticalValueCalculationService:
    """Reuse frozen references and delegate missing work to a replaceable criterion backend."""

    def __init__(
        self,
        calculations: AbstractCriticalValueService,
        references: AbstractCriticalValueReferenceDAO,
        *,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        self._progress = progress if progress is not None else NullProgressObserver()
        self._calculations, self._references = calculations, references

    def execute(self, task: CriticalValueTask) -> None:
        """Link completed library results only after durable calculation succeeds."""
        if not isinstance(task, CriticalValueTask):
            raise TypeError("Critical-value calculation requires CriticalValueTask")
        with self._progress.open("Critical values", total=len(task.series), unit="series") as scope:
            for series in task.series:
                experiment = series.samples.experiment_name
                missing = []
                for level in task.significance_levels:
                    work_id = CriticalValueResultReference.key_for(series, level)
                    reference = self._references.read(experiment, work_id)
                    if reference is None:
                        missing.append(level)
                    else:
                        self._calculations.read(reference.calculation_id, series, level)
                if not missing:
                    scope.advance()
                    continue
                scope.phase("Calculating statistics and native critical values")
                calculation_id = self._calculations.calculate(
                    series,
                    tuple(missing),
                    read_batch_size=task.read_batch_size,
                    maximum=task.catalog_max_statistics,
                    write_batch_size=task.write_batch_size,
                    parallel_workers=task.parallel_workers,
                    failure_policy=task.failure_policy,
                    failure_threshold=task.failure_threshold,
                )
                scope.phase("Saving experiment references")
                self._references.write_batch(
                    [
                        CriticalValueResultReference(
                            experiment, CriticalValueResultReference.key_for(series, level), calculation_id
                        )
                        for level in missing
                    ]
                )
                scope.advance()
                scope.persisted()
