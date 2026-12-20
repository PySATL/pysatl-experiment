"""Test real process and thread pools through the public scheduler API."""

import os
from _thread import LockType
from collections import defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import BrokenExecutor
from dataclasses import dataclass, field
from functools import partial
from multiprocessing import get_context
from multiprocessing.synchronize import Barrier as ProcessBarrier
from threading import Barrier, Event, Lock, get_ident
from typing import Literal, cast
from uuid import uuid4

import pytest

from pysatl_experiment.parallel import Scheduler, TaskFailuresExceededError, no_context
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


Backend = Literal["thread", "process"]


def add(value: int, context: None, *, increment: int = 1) -> int:
    return value + increment


def return_none(context: None) -> None:
    return None


def fail(context: None) -> None:
    raise TimeoutError("task timeout")


def failed_factory() -> None:
    raise RuntimeError("factory failed")


@dataclass(frozen=True)
class Multiply:
    value: int

    def __call__(self, context: None) -> int:
        return self.value * 2


def worker_owner() -> tuple[int, int]:
    return os.getpid(), get_ident()


def context_token() -> str:
    return uuid4().hex


@dataclass
class WorkerContext:
    barrier: Barrier | ProcessBarrier | None
    owner: tuple[int, int] = field(default_factory=worker_owner)
    token: str = field(default_factory=context_token)
    calls: int = 0
    # The context is intentionally unpicklable and must be created in its worker.
    lock: LockType = field(default_factory=Lock)


def make_context(barrier: Barrier | ProcessBarrier | None) -> WorkerContext:
    return WorkerContext(barrier)


def visit(context: WorkerContext) -> tuple[tuple[int, int], str, int]:
    assert context.owner == worker_owner()
    assert context.barrier is not None
    context.calls += 1
    context.barrier.wait(timeout=10)
    return context.owner, context.token, context.calls


def identify(context: WorkerContext) -> tuple[str, int]:
    assert context.owner == worker_owner()
    context.calls += 1
    return context.token, context.calls


@pytest.mark.parametrize("backend", ["thread", "process"])
def test_functions_callable_objects_and_none_results(backend: Backend) -> None:
    with Scheduler(2, no_context, backend=backend) as scheduler:
        assert sorted(scheduler.run(Multiply(i) for i in range(20))) == list(range(0, 40, 2))
        assert scheduler.submit(partial(add, 10, increment=5)).result(timeout=10) == 15
        assert scheduler.run([return_none]) == [None]
        assert scheduler.run(iter(())) == []


@pytest.mark.parametrize("backend", ["thread", "process"])
def test_context_is_worker_local_and_reused(backend: Backend) -> None:
    barrier = get_context("spawn").Barrier(2) if backend == "process" else Barrier(2)
    with Scheduler(2, partial(make_context, barrier), backend=backend) as scheduler:
        results = scheduler.run([visit] * 8)
    workers: defaultdict[tuple[int, int], list[tuple[str, int]]] = defaultdict(list)
    for owner, token, count in results:
        workers[owner].append((token, count))
    assert len(workers) == 2
    for owner, calls in workers.items():
        assert len({token for token, _ in calls}) == 1
        assert sorted(count for _, count in calls) == [1, 2, 3, 4]
        assert owner != worker_owner()
        if backend == "process":
            assert owner[0] != os.getpid()


@pytest.mark.parametrize("backend", ["thread", "process"])
def test_lifecycle_reuses_context_until_pool_restarts(backend: Backend) -> None:
    scheduler = Scheduler(1, partial(make_context, None), backend=backend)
    with pytest.raises(RuntimeError, match="not started"):
        scheduler.submit(identify)
    with pytest.raises(RuntimeError, match="not started"):
        scheduler.run([])
    with scheduler:
        with pytest.raises(RuntimeError, match="already running"):
            scheduler.start()
        token, count = scheduler.run([identify])[0]
        assert count == 1
        assert scheduler.run([identify]) == [(token, 2)]
    with pytest.raises(RuntimeError, match="not started"):
        scheduler.submit(identify)
    scheduler.shutdown()
    with scheduler:
        new_token, count = scheduler.run([identify])[0]
        assert new_token != token and count == 1


@pytest.mark.parametrize("backend", ["thread", "process"])
def test_task_failure_propagates_and_stops_consuming_input(backend: Backend) -> None:
    def tasks() -> Iterator[Callable[[None], None]]:
        yield fail
        pytest.fail("The scheduler consumed input after a failed task")

    with Scheduler(1, no_context, backend=backend, max_pending=1) as scheduler:
        with pytest.raises(TimeoutError, match="task timeout"):
            scheduler.run(tasks())


@pytest.mark.parametrize("backend", ["thread", "process"])
@pytest.mark.parametrize("policy", list(TaskFailurePolicy))
def test_context_factory_failure_is_propagated(backend: Backend, policy: TaskFailurePolicy) -> None:
    with Scheduler(1, failed_factory, backend=backend) as scheduler:
        with pytest.raises(BrokenExecutor):
            scheduler.run([return_none], failure_policy=policy, failure_threshold=1.0)


@pytest.mark.parametrize("max_pending", [None, 1, 3])
def test_input_is_lazy_and_submitted_work_is_bounded(max_pending: int | None) -> None:
    produced: list[int] = []
    bound = max_pending if max_pending is not None else 2

    def tasks() -> Iterator[Multiply]:
        for value in range(100):
            produced.append(value)
            yield Multiply(value)

    with Scheduler(1, no_context, backend="thread", max_pending=max_pending) as scheduler:
        results = scheduler.iterate_results(tasks())
        try:
            assert produced == []
            next(results)
            assert produced == list(range(bound))
            next(results)
            assert produced == list(range(bound + 1))
        finally:
            results.close()
        assert produced == list(range(bound + 1))


def _success_task(context: None) -> str:
    return "ok"


def _failing_task(context: None) -> str:
    raise ValueError("Task failed")


# Checks that a task failure is isolated, recorded and does not stop the remaining tasks.
def test_isolate_policy_records_failure_and_continues() -> None:
    tasks: list[Callable[[None], str]] = [_success_task, _failing_task, _success_task]

    with Scheduler(2, no_context, backend="thread") as scheduler:
        results = scheduler.run(tasks, failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=0.5)

    assert sorted(results, key=str) == sorted(["ok", "ok"], key=str)
    assert len(scheduler.failures) == 1
    assert scheduler.failures[0].index == 1
    assert isinstance(scheduler.failures[0].error, ValueError)


# Checks that new tasks are still submitted after a failure under the isolate policy.
def test_isolate_policy_keeps_submitting_after_failure() -> None:
    tasks: list[Callable[[None], str]] = [_failing_task, _success_task, _success_task, _success_task]

    with Scheduler(2, no_context, backend="thread") as scheduler:
        results = scheduler.run(tasks, failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=1.0)

    assert results == ["ok", "ok", "ok"]
    assert len(scheduler.failures) == 1


# Checks that the failure records are reset between iterate_results calls.
def test_failures_are_reset_between_runs() -> None:
    with Scheduler(2, no_context, backend="thread") as scheduler:
        scheduler.run([_failing_task], failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=1.0)
        assert len(scheduler.failures) == 1

        scheduler.run([_success_task])
        assert scheduler.failures == []


# Checks that exceeding the failure threshold escalates to TaskFailuresExceededError after draining.
def test_isolate_policy_escalates_when_threshold_exceeded() -> None:
    tasks: list[Callable[[None], str]] = [_failing_task, _failing_task, _success_task, _success_task]

    with Scheduler(2, no_context, backend="thread") as scheduler:
        with pytest.raises(TaskFailuresExceededError, match="2 of 4 tasks failed"):
            scheduler.run(tasks, failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=0.25)

    assert len(scheduler.failures) == 2


# Checks that a failure share equal to the threshold does not escalate.
def test_isolate_policy_allows_failures_at_threshold() -> None:
    tasks: list[Callable[[None], str]] = [_failing_task, _success_task, _success_task, _success_task]

    with Scheduler(2, no_context, backend="thread") as scheduler:
        results = scheduler.run(tasks, failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=0.25)

    assert results == ["ok", "ok", "ok"]


# Checks that out-of-range failure thresholds are rejected.
@pytest.mark.parametrize("threshold", [-0.1, 1.1])
def test_invalid_failure_threshold_raises_value_error(threshold: float) -> None:
    scheduler = Scheduler(2, no_context, backend="thread")

    with pytest.raises(ValueError, match="failure_threshold"):
        list(scheduler.iterate_results([_success_task], failure_threshold=threshold))


# Checks that the fail-fast policy remains the default and re-raises task exceptions.
def test_fail_fast_policy_is_default() -> None:
    with pytest.raises(ValueError, match="Task failed"), Scheduler(2, no_context, backend="thread") as scheduler:
        tasks: list[Callable[[None], str]] = [_success_task, _failing_task]
        scheduler.run(tasks)


def test_ready_results_do_not_wait_for_slow_tasks() -> None:
    release = Event()

    def slow(context: None) -> str:
        assert release.wait(timeout=10), "Ready tasks were blocked behind a slow task"
        return "slow"

    def unblock(context: None) -> str:
        release.set()
        return "unblock"

    tasks: list[Callable[[None], int | str]] = [slow, Multiply(1), Multiply(2), unblock]
    with Scheduler(2, no_context, backend="thread", max_pending=2) as scheduler:
        try:
            results = scheduler.run(tasks)
            assert set(results) == {"slow", 2, 4, "unblock"}
        finally:
            release.set()


def test_closing_iterator_cancels_queued_tasks() -> None:
    release = Event()
    executed: list[str] = []

    def blocked(context: None) -> None:
        assert release.wait(timeout=10)

    def queued(context: None) -> None:
        executed.append("queued")

    tasks: list[Callable[[None], int | None]] = [Multiply(1), blocked, queued]
    with Scheduler(1, no_context, backend="thread", max_pending=3) as scheduler:
        results = scheduler.iterate_results(tasks)
        try:
            assert next(results) == 2
            results.close()
        finally:
            release.set()
    assert executed == []


def test_input_failure_is_propagated() -> None:
    def tasks() -> Iterator[Multiply]:
        yield Multiply(1)
        raise ValueError("input failed")

    with Scheduler(1, no_context, backend="thread") as scheduler:
        with pytest.raises(ValueError, match="input failed"):
            scheduler.run(tasks())


def test_concurrent_thread_pools_have_independent_contexts() -> None:
    with (
        Scheduler(1, partial(make_context, None), backend="thread") as first,
        Scheduler(1, partial(make_context, None), backend="thread") as second,
    ):
        one = first.submit(identify).result(timeout=10)
        two = second.submit(identify).result(timeout=10)
        assert one[0] != two[0]
        assert first.submit(identify).result(timeout=10) == (one[0], 2)
        assert second.submit(identify).result(timeout=10) == (two[0], 2)


@pytest.mark.parametrize("value", [0, -1, True, False, 1.5, "2", None])
def test_invalid_worker_counts_are_rejected(value: int | float | str | None) -> None:
    with pytest.raises(ValueError, match="max_workers"):
        Scheduler(cast(int, value), no_context)


@pytest.mark.parametrize("value", [0, -1, True, False, 1.5, "2"])
def test_invalid_pending_limits_are_rejected(value: int | float | str) -> None:
    with pytest.raises(ValueError, match="max_pending"):
        Scheduler(1, no_context, max_pending=cast(int, value))


def test_invalid_backend_is_rejected() -> None:
    with pytest.raises(ValueError, match="backend"):
        Scheduler(1, no_context, backend=cast(Backend, "unknown"))


def test_bounded_failure_examples_do_not_limit_threshold_count() -> None:
    with Scheduler(1, no_context, backend="thread", max_pending=1) as scheduler:
        with pytest.raises(TaskFailuresExceededError, match="3 of 3"):
            scheduler.run(iter([_failing_task] * 3), failure_policy=TaskFailurePolicy.ISOLATE, failure_threshold=0.5)
        assert len(scheduler.failures) == 1
        assert scheduler.failures[0].error.__traceback__ is None
