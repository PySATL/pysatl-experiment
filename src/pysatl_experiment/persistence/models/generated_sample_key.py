"""Logical identity of a generated sample."""

from dataclasses import dataclass

from pysatl_experiment.persistence._validation import require_integer, require_name


@dataclass(frozen=True)
class GeneratedSampleKey:
    """Identify a sample within an experiment and reproducible generation series.

    Services supply series_id from the resolved generation specification,
    including its seed and generator identity. Scenario names alone are not
    sufficient. sample_index is zero-based within a series and sample size.
    """

    experiment_name: str
    series_id: str
    sample_size: int
    sample_index: int

    def __post_init__(self) -> None:
        """Validate persistence data before it reaches a DAO."""
        require_name(self.experiment_name, "experiment_name")
        require_name(self.series_id, "series_id")
        require_integer(self.sample_size, "sample_size", minimum=1)
        require_integer(self.sample_index, "sample_index")
