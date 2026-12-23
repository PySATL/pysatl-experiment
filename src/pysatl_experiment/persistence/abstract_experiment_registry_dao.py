"""Storage contract for globally named experiment registrations."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from uuid import UUID

from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration


class AbstractExperimentRegistryDAO(ABC):
    """Keep name ownership until permanent deletion has completed."""

    @abstractmethod
    def register(self, registration: ExperimentRegistration) -> ExperimentRegistration:
        """Return the canonical registration, rejecting name or configuration ownership conflicts."""

    @abstractmethod
    def read(self, name: str) -> ExperimentRegistration | None:
        """Find the kind, source file, and storage of a registered name."""

    @abstractmethod
    def read_batch(self, *, cursor: str | None = None, limit: int = 100) -> DataBatch[ExperimentRegistration]:
        """Read registrations in stable name order without creating storage."""

    @abstractmethod
    def execution(self, registration: ExperimentRegistration) -> AbstractContextManager[UUID | None]:
        """Reserve a name and yield the verified recovery scope when supported."""

    def recovery(self, name: str) -> AbstractContextManager[tuple[ExperimentRegistration, UUID]]:
        """Hold the matching registration and lock for the entire repair transaction."""
        raise ValueError("This registry does not support execution recovery")

    @abstractmethod
    def begin_deletion(self, registration: ExperimentRegistration) -> None:
        """Reserve the exact registration for deletion, rejecting further runs."""

    @abstractmethod
    def release_deletion(self, registration: ExperimentRegistration) -> None:
        """Release the cleanup owner on failure, keeping its retryable deleting state."""

    @abstractmethod
    def remove(self, registration: ExperimentRegistration) -> None:
        """Remove the exact deleting registration after its data and file are removed."""
