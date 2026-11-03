"""Explicit scope for deleting timing observations."""

from dataclasses import dataclass

from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery


@dataclass(frozen=True)
class TimeComplexityResultDeleteScope:
    """Delete exactly the selected timing results without deleting samples."""

    query: TimeComplexityResultQuery
