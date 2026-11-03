"""Produce generation keys lazily from an exact bounded selector."""

from typing_extensions import override

from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader


class GenerationKeyReader(AbstractItemReader[GeneratedSampleKey]):
    """Read key descriptions without querying storage or allocating sample arrays."""

    def __init__(self, samples: GeneratedSampleQuery) -> None:
        if samples.series_id is None or samples.sample_size is None:
            raise ValueError("Generation requires an exact series_id and sample_size")
        if samples.sample_index_start is None or samples.sample_index_stop is None:
            raise ValueError("Generation requires a bounded sample-index range")
        self._experiment_name = samples.experiment_name
        self._series_id = samples.series_id
        self._sample_size = samples.sample_size
        self._indices = iter(range(samples.sample_index_start, samples.sample_index_stop))

    @override
    def read(self) -> GeneratedSampleKey | None:
        """Return the next key in index order or None after exhaustion."""
        index = next(self._indices, None)
        if index is None:
            return None
        return GeneratedSampleKey(self._experiment_name, self._series_id, self._sample_size, index)
