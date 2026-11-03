"""Compose plan segments without copying their task objects."""

from collections.abc import Iterator, Sequence
from typing import overload

from typing_extensions import override

from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem


class PlanItemSequence(Sequence[ExperimentPlanItem]):
    """Compose prepared segments while sharing their task objects."""

    def __init__(self, parts: tuple[Sequence[ExperimentPlanItem], ...]) -> None:
        self._parts = parts
        self._length = sum(len(part) for part in parts)

    @override
    def __len__(self) -> int:
        return self._length

    @override
    def __iter__(self) -> Iterator[ExperimentPlanItem]:
        for part in self._parts:
            yield from part

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Sequence):
            return NotImplemented
        return len(self) == len(other) and all(left == right for left, right in zip(self, other, strict=True))

    @overload
    def __getitem__(self, index: int) -> ExperimentPlanItem: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[ExperimentPlanItem]: ...

    @override
    def __getitem__(self, index: int | slice) -> ExperimentPlanItem | Sequence[ExperimentPlanItem]:
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self._length)))
        position = index + self._length if index < 0 else index
        if not 0 <= position < self._length:
            raise IndexError(index)
        for part in self._parts:
            if position < len(part):
                return part[position]
            position -= len(part)
        raise IndexError(index)
