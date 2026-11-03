"""Small key datasets used by planning test doubles."""

from dataclasses import dataclass, field

from pysatl_experiment.persistence.models import GeneratedSampleKey, TimeComplexityResultKey


@dataclass
class SavedKeys:
    """Keep only fixture keys without allocating sample payloads."""

    samples: list[GeneratedSampleKey] = field(default_factory=list)
    results: list[TimeComplexityResultKey] = field(default_factory=list)
