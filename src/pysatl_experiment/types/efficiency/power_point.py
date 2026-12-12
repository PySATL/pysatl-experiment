"""One compact observation on an empirical power curve."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PowerPoint:
    """Retain the source identifier and exact binomial counts for one sample size."""

    sample_size: int
    result_id: str
    samples_count: int
    rejected_count: int

    @property
    def power(self) -> float:
        """Return the fraction of rejected null hypotheses."""
        return self.rejected_count / self.samples_count
