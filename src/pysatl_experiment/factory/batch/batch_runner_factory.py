"""Compose sequential or scheduled batch runners with scoped worker pools."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import partial
from typing import Literal

from typing_extensions import override

from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
from pysatl_experiment.loggers.multiprocessing import WorkerLogListener, configure_worker_logging
from pysatl_experiment.parallel.scheduler import Scheduler, no_context
from pysatl_experiment.service.abstract_batch_runner import AbstractBatchRunner
from pysatl_experiment.service.batch.batch_runner import BatchRunner
from pysatl_experiment.service.batch.observer.progress_bar_batch_observer import ProgressBarBatchObserver
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


class BatchRunnerFactory(AbstractBatchRunnerFactory):
    """Use one worker sequentially and larger worker counts in a bounded pool.

    Enable show_progress to provide a scoped Rich observer for each batch run.
    Explicit run observers take precedence over this presentation default.
    """

    def __init__(self, *, backend: Literal["process", "thread"] = "process", show_progress: bool = False) -> None:
        if backend not in ("process", "thread"):
            raise ValueError("backend must be 'process' or 'thread'")
        self._backend = backend
        self._observer_factory = ProgressBarBatchObserver if show_progress else None

    @override
    @contextmanager
    def create(
        self,
        *,
        write_batch_size: int,
        parallel_workers: int,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> Iterator[AbstractBatchRunner]:
        """Release a task's pool after success or failure without retaining sessions."""
        for name, value in (("write_batch_size", write_batch_size), ("parallel_workers", parallel_workers)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        with ExitStack() as resources:
            scheduler = None
            if parallel_workers > 1:
                initialize: Callable[[], None] = no_context
                if self._backend == "process":
                    listener = resources.enter_context(WorkerLogListener())
                    initialize = partial(configure_worker_logging, listener.queue, listener.level)
                scheduler = resources.enter_context(Scheduler(parallel_workers, initialize, backend=self._backend))
            yield BatchRunner(
                scheduler,
                write_batch_size=write_batch_size,
                observer_factory=self._observer_factory,
                failure_policy=failure_policy,
                failure_threshold=failure_threshold,
            )
