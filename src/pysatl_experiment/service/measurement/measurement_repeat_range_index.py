"""Index measurement assignments as half-open ranges of active repeats."""

from collections.abc import Generator, Iterable, Iterator
from itertools import groupby
from types import TracebackType

from typing_extensions import Self

from pysatl_experiment.types.planning.time_complexity_measurement_assignment import TimeComplexityMeasurementAssignment


class MeasurementRepeatRangeIndex:
    """Sort boundary events once and track overlapping assignments with counters.

    Boundary metadata is stored in memory; observations are read in batches.
    Iteration visits each boundary once and emits only nonempty active ranges.
    """

    def __init__(self, assignments: Iterable[TimeComplexityMeasurementAssignment]) -> None:
        self._events = sorted(self._boundaries(assignments))

    @staticmethod
    def _boundaries(assignments: Iterable[TimeComplexityMeasurementAssignment]) -> Iterator[tuple[int, int, int]]:
        for assignment in assignments:
            query = assignment.results
            lower, upper = query.samples.sample_index_start, query.samples.sample_index_stop
            if lower is None or upper is None:
                raise ValueError("Measurement assignments require bounded intervals")
            if query.repeat_index is None:
                raise ValueError("Expected an exact repeat index")
            if lower != upper:
                yield lower, query.repeat_index, 1
                yield upper, query.repeat_index, -1

    def iterate_ranges(self) -> Generator[tuple[int, int, tuple[int, ...]], None, None]:
        """Yield ordered disjoint ranges and the repeats required throughout each."""
        active: dict[int, int] = {}
        previous: int | None = None
        repeats: tuple[int, ...] = ()
        pending: tuple[int, int, tuple[int, ...]] | None = None
        for boundary, changes in groupby(self._events, key=lambda event: event[0]):
            if previous is not None and previous < boundary and active:
                if pending is not None and pending[1] == previous and pending[2] == repeats:
                    pending = (pending[0], boundary, repeats)
                else:
                    if pending is not None:
                        yield pending
                    pending = (previous, boundary, repeats)
            changed = False
            for repeat, repeat_changes in groupby(changes, key=lambda event: event[1]):
                delta = sum(event[2] for event in repeat_changes)
                previous_count = active.get(repeat, 0)
                count = previous_count + delta
                changed = changed or bool(previous_count) != bool(count)
                if count:
                    active[repeat] = count
                else:
                    active.pop(repeat, None)
            if changed:
                repeats = tuple(sorted(active))
            previous = boundary
        if pending is not None:
            yield pending

    def close(self) -> None:
        """Release sorted boundary events."""
        self._events.clear()

    def __enter__(self) -> Self:
        """Hold interval metadata during one reader scope."""
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Release metadata after normal completion or failure."""
        self.close()
