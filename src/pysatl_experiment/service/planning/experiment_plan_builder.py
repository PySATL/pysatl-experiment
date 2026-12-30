"""Prepare bounded task snapshots for a plan."""

from collections.abc import Iterable, Sequence
from contextlib import ExitStack, nullcontext
from itertools import chain, islice
from tempfile import TemporaryFile
from types import TracebackType
from typing import BinaryIO, TypeVar, cast

from typing_extensions import Self

from pysatl_experiment.service.planning._paged_snapshot import _PagedSnapshot
from pysatl_experiment.types.planning.experiment_plan import AtomicScope, ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.plan_item_sequence import PlanItemSequence


ItemT = TypeVar("ItemT")


class ExperimentPlanBuilder:
    """Preserve planning decisions as repeatable bounded sequences."""

    def __init__(self, *, atomic: AtomicScope = nullcontext) -> None:
        self._atomic = atomic
        self._resources = ExitStack()
        self._atomic_prefix = 0
        self._parts: list[Sequence[ExperimentPlanItem]] = []

    def append(self, item: ExperimentPlanItem) -> None:
        """Append one small assignment, which may refer to a prepared sequence."""
        self._parts.append((item,))

    def snapshot(self, items: Iterable[ItemT]) -> Sequence[ItemT]:
        """Spill large streams to private pages and retain small tuples directly."""
        iterator = iter(items)
        first = tuple(islice(iterator, 1025))
        if len(first) <= 1024:
            return first
        return _PagedSnapshot(
            first[:-1],
            chain(first[-1:], iterator),
            cast("BinaryIO", self._resources.enter_context(TemporaryFile())),
            cast("BinaryIO", self._resources.enter_context(TemporaryFile())),
        )

    def extend(self, items: Iterable[ExperimentPlanItem]) -> None:
        """Append a potentially large stream of independent plan assignments."""
        self._parts.append(self.snapshot(items))

    def seal_atomic_prefix(self) -> None:
        """Require all assignments prepared so far to commit together."""
        self._atomic_prefix = sum(map(len, self._parts))

    def build(self) -> ExperimentPlan:
        """Build a plan from the captured assignments."""
        sequence = PlanItemSequence(tuple(self._parts))
        return ExperimentPlan(
            sequence if sequence else (),
            release=self._resources.pop_all().close,
            atomic_prefix=self._atomic_prefix,
            atomic=self._atomic,
        )

    def __enter__(self) -> Self:
        """Keep partial assignments scoped to this builder."""
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Release the builder references after planning."""
        self._resources.close()
        self._parts.clear()
