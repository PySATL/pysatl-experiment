"""Explicit scope for deleting generated samples."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


@dataclass(frozen=True)
class GeneratedSampleDeleteScope:
    """Delete exactly the samples selected by query, never other entities.

    A query specifying only experiment_name explicitly selects all samples
    of that experiment. Related timing results are not implicitly deleted.
    """

    query: GeneratedSampleQuery
