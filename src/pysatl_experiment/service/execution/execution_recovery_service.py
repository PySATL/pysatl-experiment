"""Explicit recovery of interrupted registered attempts."""

from datetime import datetime, timezone

from pysatl_experiment.persistence.abstract_execution_recovery_dao import AbstractExecutionRecoveryDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.execution_recovery_result import ExecutionRecoveryResult
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.registered_connection import runtime_connection


class ExecutionRecoveryService:
    """Keep the registration reserved until history changes have committed."""

    def __init__(
        self, registry: AbstractExperimentRegistryDAO, recovery: AbstractExecutionRecoveryDAO, loader: ConfigLoader
    ) -> None:
        self._registry = registry
        self._recovery = recovery
        self._loader = loader

    def recover(self, name: str) -> ExecutionRecoveryResult:
        """Resolve credentials only for the database bound to this locked registration."""
        with self._registry.recovery(name) as (registration, scope_id):
            return self._recovery.recover(
                runtime_connection(self._loader, registration),
                name,
                registration.experiment_type,
                scope_id,
                datetime.now(timezone.utc),
            )
