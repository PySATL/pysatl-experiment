"""Bounded parallel execution with a context created once per worker."""

from collections.abc import Callable, Generator, Iterable
from concurrent.futures import (
    FIRST_COMPLETED,
    BrokenExecutor,
    Executor,
    Future,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    wait,
)
from dataclasses import dataclass
from multiprocessing import get_context
from threading import local
from types import TracebackType
from typing import Generic, Literal, TypeVar, cast

from pysatl_experiment.exception.task_failures_exceeded_error import (
    TaskFailuresExceededError as TaskFailuresExceededError,
)
from pysatl_experiment.parallel.task_outcomes import TaskOutcomes
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


C = TypeVar("C")
R = TypeVar("R")


@dataclass
class TaskFailure:
    """
    Record of a single failed task.

    Attributes
    ----------
    index : int
        Position of the failed task in the submitted task sequence.
    error : Exception
        Exception raised by the task.
    """

    index: int
    error: Exception


class _WorkerState(local):
    context: object


_worker_state = _WorkerState()


def no_context() -> None:
    """Create an empty context for tasks that need no shared worker resources."""
    return None


def _initialize_worker(factory: Callable[[], object]) -> None:
    _worker_state.context = factory()


def _execute_task(task: Callable[[C], R]) -> R:
    return task(cast(C, _worker_state.context))


class Scheduler(Generic[C]):
    """Execute callables receiving a worker-local context and returning any result.

    The factory runs once in each worker started by the pool. In process mode,
    factories, tasks and results must be picklable; the context stays in its
    worker. Contexts should hold reusable clients or session factories, while
    tasks/storage operations manage their own transactions and sessions.

    ``iterate_results`` limits submitted but unconsumed tasks to ``max_pending``
    (default: twice ``max_workers``). Individual ``submit`` calls are unbounded.
    Results arrive as available, without preserving input order. Exceptions
    propagate; cancellation never interrupts tasks that are already running.
    """

    def __init__(
        self,
        max_workers: int,
        context_factory: Callable[[], C],
        *,
        backend: Literal["process", "thread"] = "process",
        max_pending: int | None = None,
    ) -> None:
        for name, value in (("max_workers", max_workers), ("max_pending", max_pending)):
            if name == "max_pending" and value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if backend not in ("process", "thread"):
            raise ValueError("backend must be 'process' or 'thread'")
        self.max_workers = max_workers
        self.max_pending = max_pending if max_pending is not None else 2 * max_workers
        self.context_factory = context_factory
        self.backend = backend
        self.failures: list[TaskFailure] = []
        self._executor: Executor | None = None

    def __enter__(self) -> "Scheduler[C]":
        """Start a pool whose workers own their contexts."""
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Wait for running tasks; cancel queued work when leaving with an error."""
        self.shutdown(cancel_futures=exc_type is not None)

    def start(self) -> None:
        """Start a fresh pool, rejecting an already running scheduler."""
        if self._executor is not None:
            raise RuntimeError("Scheduler is already running.")
        if self.backend == "process":
            self._executor = ProcessPoolExecutor(
                max_workers=self.max_workers,
                mp_context=get_context("spawn"),
                initializer=_initialize_worker,
                initargs=(self.context_factory,),
            )
        else:
            self._executor = ThreadPoolExecutor(
                max_workers=self.max_workers,
                initializer=_initialize_worker,
                initargs=(self.context_factory,),
            )

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        """Release the pool, optionally cancelling work that has not started."""
        executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=cancel_futures)

    def _running_executor(self) -> Executor:
        if self._executor is None:
            raise RuntimeError("Scheduler is not started. Use 'with Scheduler(...) as scheduler:'.")
        return self._executor

    def submit(self, task: Callable[[C], R]) -> Future[R]:
        """Submit one task; its context is supplied by the worker."""
        return self._running_executor().submit(_execute_task, task)

    def _remember_failure(self, index: int, error: Exception) -> None:
        # Avoid retaining every failed input through exception traceback frames.
        if len(self.failures) < self.max_pending:
            self.failures.append(TaskFailure(index=index, error=error.with_traceback(None)))

    def iterate_results(
        self,
        tasks: Iterable[Callable[[C], R]],
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> Generator[R, None, None]:
        """Lazily execute tasks with bounded buffering and yield ready results.

        Parameters
        ----------
        tasks : Iterable[Callable[[C], R]]
            Tasks to execute; each receives the worker-local context. The threshold uses completed tasks.
        failure_policy : TaskFailurePolicy, default=TaskFailurePolicy.FAIL_FAST
            ``FAIL_FAST`` re-raises the first task exception and aborts the
            iteration. ``ISOLATE`` logs the exception, keeps up to max_pending examples in
            ``self.failures`` and continues with the remaining tasks.
        failure_threshold : float, default=0.01
            Maximum allowed share of failed tasks under the ``ISOLATE``
            policy. When the observed share is higher, the remaining results are
            still drained and ``TaskFailuresExceededError`` is raised after the
            iteration completes.

        Raises
        ------
        ValueError
            If ``failure_threshold`` is outside the [0, 1] range.
        TaskFailuresExceededError
            If the share of failed tasks exceeds ``failure_threshold`` under
            the ``ISOLATE`` policy.

        Notes
        -----
        Close the iterator when abandoning it early to cancel its pending work.
        Cancellation is best effort; tasks already running may still complete.
        """
        if not 0.0 <= failure_threshold <= 1.0:
            raise ValueError("failure_threshold must be in the [0, 1] range.")
        outcomes = TaskOutcomes()
        self.failures = []

        executor = self._running_executor()
        source = iter(tasks)
        indexed_source = enumerate(source)
        pending: dict[Future[R], int] = {}

        def submit_next() -> bool:
            try:
                index, task = next(indexed_source)
            except StopIteration:
                return False
            pending[executor.submit(_execute_task, task)] = index
            return True

        try:
            for _ in range(self.max_pending):
                if not submit_next():
                    break
            while pending:
                done, _ = wait(set(pending), return_when=FIRST_COMPLETED)
                for future in done:
                    index = pending.pop(future)
                    try:
                        result = future.result()
                    except BrokenExecutor:
                        raise
                    except Exception as exc:
                        outcomes.handle_failure(index, failure_policy)
                        self._remember_failure(index, exc)
                    else:
                        outcomes.record()
                        yield result
                    submit_next()
        finally:
            for future in pending:
                future.cancel()

        outcomes.check(failure_threshold)

    def run(
        self,
        tasks: Iterable[Callable[[C], R]],
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> list[R]:
        """Collect results in availability order; use iterate_results for streaming."""
        return list(self.iterate_results(tasks, failure_policy=failure_policy, failure_threshold=failure_threshold))
