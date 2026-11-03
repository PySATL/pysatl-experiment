"""Read an assigned contiguous sample interval with bounded cursor pages."""

from collections.abc import Iterator

from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader


class GeneratedSampleReader(AbstractItemReader[GeneratedSample]):
    """Fail on missing or misordered observations rather than silently skipping work."""

    def __init__(self, dao: AbstractGeneratedSampleDAO, query: GeneratedSampleQuery, limit: int) -> None:
        if query.series_id is None or query.sample_size is None:
            raise ValueError("Statistic reads require an exact series and size")
        if query.sample_index_start is None or query.sample_index_stop is None or limit <= 0:
            raise ValueError("Statistic reads require bounded indices and positive page size")
        self._iterator = self._read(dao, query, limit)

    @override
    def read(self) -> GeneratedSample | None:
        """Return the next detached sample or None after checking completeness."""
        return next(self._iterator, None)

    @staticmethod
    def _read(dao: AbstractGeneratedSampleDAO, query: GeneratedSampleQuery, limit: int) -> Iterator[GeneratedSample]:
        if query.sample_index_start is None:
            raise ValueError("Expected a bounded interval")
        expected = query.sample_index_start
        cursor = None
        while True:
            batch = dao.read_batch(query, cursor=cursor, limit=limit)
            for sample in batch.items:
                key = sample.key
                if (
                    key.experiment_name != query.experiment_name
                    or key.series_id != query.series_id
                    or key.sample_size != query.sample_size
                    or key.sample_index != expected
                ):
                    raise ValueError("Missing, duplicate, or unexpected generated sample")
                expected += 1
                yield sample
            if batch.next_cursor is None:
                break
            cursor = batch.next_cursor
        if expected != query.sample_index_stop:
            raise ValueError("Incomplete generated sample interval")
