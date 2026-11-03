"""Prepare in-memory task snapshots for a plan."""

from collections.abc import Iterable, Sequence
from types import TracebackType
from typing import TypeVar

from typing_extensions import Self

from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.planning.plan_item_sequence import PlanItemSequence


ItemT = TypeVar("ItemT")


class ExperimentPlanBuilder:
    """Preserve planning decisions as repeatable in-memory sequences."""

    def __init__(self) -> None:
        self._parts: list[Sequence[ExperimentPlanItem]] = []

    def append(self, item: ExperimentPlanItem) -> None:
        """Append one small assignment, which may refer to a prepared sequence."""
        self._parts.append((item,))

    def snapshot(self, items: Iterable[ItemT]) -> Sequence[ItemT]:
        """Capture prepared metadata as a repeatable in-memory tuple."""
        return tuple(items)

    def extend(self, items: Iterable[ExperimentPlanItem]) -> None:
        """Append a potentially large stream of independent plan assignments."""
        self._parts.append(self.snapshot(items))

    def build(self) -> ExperimentPlan:
        """Build a plan from the captured assignments."""
        sequence = PlanItemSequence(tuple(self._parts))
        return ExperimentPlan(sequence if sequence else ())

    def __enter__(self) -> Self:
        """Keep partial assignments scoped to this builder."""
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Release the builder references after planning."""
        self._parts.clear()
