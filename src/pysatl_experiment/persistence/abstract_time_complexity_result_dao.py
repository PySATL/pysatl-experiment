"""Replaceable access to raw time complexity results."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.persistence.models.time_complexity_result_key import TimeComplexityResultKey
from pysatl_experiment.persistence.queries.time_complexity_result_delete_scope import TimeComplexityResultDeleteScope
from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery


class AbstractTimeComplexityResultDAO(ABC):
    """Access timing results without calculating timings or planning work.

    Implementations release sessions and transactions before returning and
    read in a stable deterministic order on an unchanged dataset. Read methods
    reject nonpositive limits and invalid or mismatched cursors with ValueError.
    Cursors belong to the original query and read operation; the page size
    may change during traversal. Concurrent modifications do not imply snapshot
    isolation across pages. Results are detached before returning.
    Reading never creates or modifies stored data. Selecting sample keys does
    not require corresponding sample rows or loading sample observations.
    """

    @abstractmethod
    def count(self, query: TimeComplexityResultQuery) -> int:
        """Count matching measured blocks, not calls or independent samples."""

    @abstractmethod
    def read_batch(
        self, query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResult]:
        """Read at most limit measured blocks; None starts a new traversal."""

    @abstractmethod
    def read_keys_batch(
        self, query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResultKey]:
        """Read only keys so planning can detect missing sessions or repeats."""

    @abstractmethod
    def write_batch(self, results: Sequence[TimeComplexityResult]) -> None:
        """Atomically insert one batch; an empty batch is a no-op.

        Repeating an identical record is a no-op. A key with different timing
        data, including conflicts within this batch, raises ValueError and
        rolls back the whole batch. Earlier committed batches remain intact.
        Both elapsed_ns and calls_count participate in equality. Existing
        results are never overwritten; recalculation requires explicit cleanup
        or a distinct measurement identity supplied by the calling service.
        """

    @abstractmethod
    def delete(self, scope: TimeComplexityResultDeleteScope) -> int:
        """Atomically delete selected measured blocks and return their count.

        Deletion never removes generated samples or unrelated results.
        An empty selection returns zero.
        """
