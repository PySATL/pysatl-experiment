"""Bounded gap discovery for generated sample ranges."""

from collections.abc import Iterator

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.planning.missing_range_planner import MissingRangePlanner


class CheckpointRangePlanner:
    """Read only key windows; never load observations or modify progress."""

    def __init__(self, samples: AbstractGeneratedSampleDAO) -> None:
        self._samples = samples

    def missing_samples(
        self, query: GeneratedSampleQuery, limit: int, *, empty: bool
    ) -> Iterator[GeneratedSampleQuery]:
        """Yield missing sample intervals with bounded key memory."""
        return MissingRangePlanner.plan(query, limit, self._sample_indices, empty)

    def _sample_indices(self, query: GeneratedSampleQuery, cursor: str | None, limit: int) -> DataBatch[int]:
        page = self._samples.read_keys_batch(query, cursor=cursor, limit=limit)
        return DataBatch(tuple(key.sample_index for key in page.items), page.next_cursor)
