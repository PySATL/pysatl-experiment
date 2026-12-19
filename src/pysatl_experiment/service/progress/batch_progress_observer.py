"""Connect existing batch events to common progress without assuming durability."""

from typing_extensions import override

from pysatl_experiment.service.abstract_batch_observer import AbstractBatchObserver
from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope


class BatchProgressObserver(AbstractBatchObserver):
    """Count accepted input items; writer success does not imply a committed DB."""

    def __init__(self, scope: AbstractProgressScope) -> None:
        self._scope = scope

    @override
    def processed(self, count: int) -> None:
        """Report inputs whose processing completed in the parent."""
        self._scope.advance(count)

    @override
    def filtered(self, count: int) -> None:
        """Keep filtering separate from durable progress."""

    @override
    def written(self, count: int) -> None:
        """Do not mislabel arbitrary writer callbacks as database commits."""
