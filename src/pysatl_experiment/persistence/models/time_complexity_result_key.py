"""Logical identity of an individual timing observation."""

from dataclasses import dataclass

from pysatl_experiment.persistence._validation import require_integer, require_name
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey


@dataclass(frozen=True)
class TimeComplexityResultKey:
    """Identify a measured block for one sample, criterion, and protocol.

    criterion_id includes the resolved hypothesis, criterion implementation,
    and constructor parameters. measurement_id identifies the timing protocol
    and execution environment required for reuse. Services construct these
    identifiers; DAOs do not derive them from configurations. process_run and
    repeat_index are zero-based.
    """

    sample_key: GeneratedSampleKey
    criterion_id: str
    measurement_id: str
    process_run: int
    repeat_index: int

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        require_name(self.criterion_id, "criterion_id")
        require_name(self.measurement_id, "measurement_id")
        require_integer(self.process_run, "process_run")
        require_integer(self.repeat_index, "repeat_index")
