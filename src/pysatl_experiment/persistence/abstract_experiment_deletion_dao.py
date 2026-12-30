"""Replaceable permanent cleanup of experiment-owned database records."""

from abc import ABC, abstractmethod

from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration


class AbstractExperimentDeletionDAO(ABC):
    """Remove owned data while retaining unrelated experiments and shared catalogs."""

    def validate(self, registration: ExperimentRegistration) -> None:
        """Optionally reject incompatible storage before reserving deletion."""
        return None

    @abstractmethod
    def delete(self, registration: ExperimentRegistration) -> None:
        """Delete all owned records, permitting a retry after an interrupted deletion."""
