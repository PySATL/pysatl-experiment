"""Storage boundary for standalone labelled datasets."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


class AbstractLabelledSampleDAO(ABC):
    """Persist observations and labels together."""

    @abstractmethod
    def read_indices(self, query: GeneratedSampleQuery, cursor: str | None, limit: int) -> DataBatch[int]:
        """Read a bounded page of completed indices for one series and size."""

    @abstractmethod
    def write_batch(self, items: Sequence[LabelledSample]) -> None:
        """Commit a complete labelled batch atomically."""

    @abstractmethod
    def delete(self, experiment_name: str) -> None:
        """Remove all series belonging to one experiment."""
