"""Step registrations used by time complexity planning and assembly."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TimeComplexityStepIds:
    """Allow assembly to supply matching identifiers without a global step enum."""

    deletion: str = "delete"
    generation: str = "generate"
    measurement: str = "measure_time"
    report: str = "report"

    def __post_init__(self) -> None:
        """Require distinct nonempty registration identifiers."""
        names = (self.deletion, self.generation, self.measurement, self.report)
        if any(not name.strip() for name in names) or len(set(names)) != len(names):
            raise ValueError("Time complexity step identifiers must be nonempty and distinct")
