"""Raw timing observations without report calculations."""

from dataclasses import dataclass

from pysatl_experiment.persistence._validation import require_integer
from pysatl_experiment.persistence.models.time_complexity_result_key import TimeComplexityResultKey


@dataclass(frozen=True)
class TimeComplexityResult:
    """Store total block duration in nanoseconds and the number of timed calls.

    Single-call measurements use calls_count=1. Calibrated loops retain their
    total duration and actual call count, without rounding a derived average.
    elapsed_ns is a nonnegative integer; calls_count is a positive integer.
    A zero duration is valid at the clock's resolution. Report aggregates and
    derived per-call durations are not persisted in this model.
    """

    key: TimeComplexityResultKey
    elapsed_ns: int
    calls_count: int

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        require_integer(self.elapsed_ns, "elapsed_ns")
        require_integer(self.calls_count, "calls_count", minimum=1)
