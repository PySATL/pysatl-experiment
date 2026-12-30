"""Selection of raw timing observations."""

from dataclasses import dataclass

from pysatl_experiment.persistence._validation import require_integer, require_name
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


@dataclass(frozen=True, kw_only=True)
class TimeComplexityResultQuery:
    """Intersect sample selectors and optional timing dimensions.

    samples selects measurements by their sample keys; it does not require
    reading sample payloads or joining against existing sample rows. None
    leaves a timing dimension unrestricted; zero selects the first process
    session or repeat. All supplied filters must match simultaneously.
    The labelled_only filter requires sample metadata and is rejected here.
    """

    samples: GeneratedSampleQuery
    criterion_id: str | None = None
    measurement_id: str | None = None
    process_run: int | None = None
    repeat_index: int | None = None

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        if self.samples.labelled_only:
            raise ValueError("Timing results cannot be filtered by labelled_only")
        if self.criterion_id is not None:
            require_name(self.criterion_id, "criterion_id")
        if self.measurement_id is not None:
            require_name(self.measurement_id, "measurement_id")
        if self.process_run is not None:
            require_integer(self.process_run, "process_run")
        if self.repeat_index is not None:
            require_integer(self.repeat_index, "repeat_index")
