"""Stateless progress scope for execution without presentation."""

from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope


class NullProgressScope(AbstractProgressScope):
    """Ignore updates without accumulating per-item state."""

    def advance(self, count: int = 1) -> None:
        """Ignore completed work."""

    def persisted(self, count: int = 1) -> None:
        """Ignore durable work."""

    def phase(self, description: str) -> None:
        """Ignore phase changes."""
