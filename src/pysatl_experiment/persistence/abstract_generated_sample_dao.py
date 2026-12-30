"""Replaceable access to generated samples."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


class AbstractGeneratedSampleDAO(ABC):
    """Read detached batches and persist caller-bounded batches atomically.

    Implementations own sessions and transactions and release them before
    returning. Reads use a stable deterministic order on an unchanged dataset.
    Read methods reject nonpositive limits and invalid or mismatched cursors
    with ValueError. They never create or modify stored data.
    """

    @abstractmethod
    def count(self, query: GeneratedSampleQuery) -> int:
        """Count matching samples without loading their values."""

    @abstractmethod
    def read_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSample]:
        """Read observations without labels, including observations from labelled rows."""

    @abstractmethod
    def read_labelled_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[LabelledSample]:
        """Read only labelled samples in one bounded series and size."""

    @abstractmethod
    def read_keys_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSampleKey]:
        """Read only logical keys for detecting gaps without loading samples."""

    @abstractmethod
    def write_batch(self, samples: Sequence[GeneratedSample]) -> None:
        """Atomically insert one batch; an empty batch is a no-op.

        Repeating an identical record is a no-op. A key with different values or labels,
        including conflicts within this batch, raises ValueError and rolls
        back the entire batch. Previously committed batches remain intact.
        """

    @abstractmethod
    def delete(self, scope: GeneratedSampleDeleteScope) -> int:
        """Atomically delete only selected samples and return the deleted count."""
