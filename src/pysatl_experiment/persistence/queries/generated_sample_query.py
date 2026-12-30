"""Selection of generated samples within one experiment."""

from dataclasses import dataclass

from pysatl_experiment.persistence._validation import require_index_range, require_integer, require_name


@dataclass(frozen=True, kw_only=True)
class GeneratedSampleQuery:
    """Intersect supplied filters; None leaves a dimension unrestricted.

    The optional sample-index range is half-open: start <= index < stop.
    An equal start and stop selects no samples, not the whole experiment.
    Set labelled_only to restrict reads, counts and deletion to labelled rows.
    """

    experiment_name: str
    series_id: str | None = None
    sample_size: int | None = None
    sample_index_start: int | None = None
    sample_index_stop: int | None = None
    labelled_only: bool = False

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        if not isinstance(self.labelled_only, bool):
            raise ValueError("labelled_only must be a boolean")
        require_name(self.experiment_name, "experiment_name")
        if self.series_id is not None:
            require_name(self.series_id, "series_id")
        if self.sample_size is not None:
            require_integer(self.sample_size, "sample_size", minimum=1)
        require_index_range(self.sample_index_start, self.sample_index_stop)
