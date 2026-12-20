"""Inspect registrations and historical outcomes through persistence contracts."""

from pysatl_experiment.persistence.abstract_execution_history_reader_factory import (
    AbstractExecutionHistoryReaderFactory,
)
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.registered_connection import runtime_connection


class ExperimentInspectionService:
    """Keep existing registrations usable even if their source files disappear."""

    def __init__(
        self,
        registry: AbstractExperimentRegistryDAO,
        histories: AbstractExecutionHistoryReaderFactory,
        *,
        loader: ConfigLoader | None = None,
    ) -> None:
        self._loader = loader or ConfigLoader()
        self._registry, self._histories = registry, histories

    def find(self, name: str) -> ExperimentRegistration:
        """Return a known registration without parsing its source file."""
        registration = self._registry.read(name)
        if registration is None:
            raise ValueError(f"Unknown experiment: {name!r}")
        return registration

    def list(self, *, cursor: str | None = None, limit: int = 100) -> DataBatch[ExperimentRegistration]:
        """Return one bounded registry page."""
        return self._registry.read_batch(cursor=cursor, limit=limit)

    def latest(self, name: str) -> ExperimentExecution | None:
        """Return the latest start time, independently of UUID ordering."""
        registration = self.find(name)
        with self._histories.open(runtime_connection(self._loader, registration)) as history:
            return history.latest(name)

    def runs(self, name: str, *, cursor: str | None = None, limit: int = 100) -> DataBatch[ExperimentExecution]:
        """Read one page of attempts without creating missing storage."""
        registration = self.find(name)
        with self._histories.open(runtime_connection(self._loader, registration)) as history:
            return history.read_batch(name, cursor=cursor, limit=limit)

    def execution(self, name: str, execution_id: int) -> ExperimentExecution:
        """Reject identifiers belonging to another experiment in the same database."""
        registration = self.find(name)
        with self._histories.open(runtime_connection(self._loader, registration)) as history:
            execution = history.read(execution_id)
        if (
            execution is None
            or execution.experiment_name != name
            or execution.experiment_type != registration.experiment_type
        ):
            raise ValueError(f"Unknown execution {execution_id} for experiment {name!r}")
        return execution
