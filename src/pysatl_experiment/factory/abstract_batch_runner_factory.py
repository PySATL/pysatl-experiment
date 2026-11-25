"""Create scoped batch runners and own their execution resources."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from pysatl_experiment.configuration.models.task_failure_policy import TaskFailurePolicy
from pysatl_experiment.service.abstract_batch_runner import AbstractBatchRunner


class AbstractBatchRunnerFactory(ABC):
    """Supply runners independently of experiment steps and pool implementations."""

    @abstractmethod
    def create(
        self,
        *,
        write_batch_size: int,
        parallel_workers: int,
        failure_policy: TaskFailurePolicy = TaskFailurePolicy.FAIL_FAST,
        failure_threshold: float = 0.01,
    ) -> AbstractContextManager[AbstractBatchRunner]:
        """Acquire a runner and release its execution resources on context exit."""
