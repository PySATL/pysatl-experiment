"""Storage contract for atomic repair of interrupted attempts."""

from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from pysatl_experiment.persistence.models.execution_recovery_result import ExecutionRecoveryResult


class AbstractExecutionRecoveryDAO(ABC):
    """Repair history only while the caller holds the original exclusive lock."""

    @abstractmethod
    def recover(
        self, connection: str, name: str, kind: str, scope_id: UUID, recovered_at: datetime
    ) -> ExecutionRecoveryResult:
        """Fail only matching running attempts and their running steps in one transaction."""
