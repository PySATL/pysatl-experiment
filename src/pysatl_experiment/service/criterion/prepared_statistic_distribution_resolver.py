"""Supply generated samples to the native criterion distribution calculation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pysatl_criterion.hypothesis_testing.limit_distribution import AbstractLimitDistributionResolver
from pysatl_criterion.statistics.goodness_of_fit.goodness_of_fit_statistic import AbstractGoodnessOfFitStatistic
from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.criterion.native_statistic_processor import NativeStatisticProcessor
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.batch_progress_observer import BatchProgressObserver
from pysatl_experiment.service.progress.null_progress_observer import NullProgressObserver
from pysatl_experiment.service.statistics.generated_sample_reader import GeneratedSampleReader
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory


class PreparedStatisticDistributionResolver(AbstractLimitDistributionResolver):
    """Calculate through the supplied native statistic without intermediate storage."""

    def __init__(
        self,
        samples: AbstractGeneratedSampleDAO,
        query: GeneratedSampleQuery,
        read_batch_size: int,
        maximum: int,
        runners: AbstractBatchRunnerFactory,
        *,
        write_batch_size: int = 100,
        parallel_workers: int = 1,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
        processor: AbstractItemProcessor[GeneratedSample, float] | None = None,
        progress: AbstractProgressObserver | None = None,
    ) -> None:
        if query.sample_index_start is None or query.sample_index_stop is None:
            raise ValueError("Prepared distribution requires bounded sample indices")
        count = query.sample_index_stop - query.sample_index_start
        if read_batch_size <= 0 or not 0 < count <= maximum:
            raise ValueError("Prepared distribution exceeds configured source limits")
        self._runners = runners
        self._progress = progress if progress is not None else NullProgressObserver()
        self._count = count
        self._samples, self._query, self._limit = samples, query, read_batch_size
        self._write_batch_size, self._parallel_workers = write_batch_size, parallel_workers
        self._processor = processor
        self._failure_policy, self._failure_threshold = failure_policy, failure_threshold

    @override
    def resolve(self, statistic: AbstractGoodnessOfFitStatistic, sample_size: int) -> list[float]:
        """Read samples in pages; leave source persistence and bounds to the library."""
        if sample_size != self._query.sample_size:
            raise ValueError("Prepared distribution sample size mismatch")
        reader = GeneratedSampleReader(self._samples, self._query, self._limit)
        values: list[float] = []
        with self._progress.open("Null statistics", total=self._count, unit="samples") as scope:
            with self._runners.create(
                write_batch_size=self._write_batch_size,
                parallel_workers=self._parallel_workers,
                failure_policy=self._failure_policy,
                failure_threshold=self._failure_threshold,
            ) as runner:
                runner.run(
                    reader,
                    DbBatchItemWriter(values.extend),
                    processor=self._processor or NativeStatisticProcessor(statistic),
                    observer=BatchProgressObserver(scope),
                )
        return values
