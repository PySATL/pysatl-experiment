"""Stateless progress scope for execution without presentation."""

from typing_extensions import override

from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope


class NullProgressScope(AbstractProgressScope):
    """Ignore updates without accumulating per-item state."""

    @override
    def advance(self, count: int = 1) -> None:
        """Ignore completed work."""

    @override
    def persisted(self, count: int = 1) -> None:
        """Ignore durable work."""

    @override
    def phase(self, description: str) -> None:
        """Ignore phase changes."""
