"""Disable presentation while retaining the same scoped notification contract."""

from collections.abc import Iterator
from contextlib import contextmanager

from typing_extensions import override

from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope
from pysatl_experiment.service.progress.null_progress_scope import NullProgressScope


class NullProgressObserver(AbstractProgressObserver):
    """Supply stateless scopes for programmatic execution and tests."""

    @override
    @contextmanager
    def open(
        self, description: str, *, total: int | None = None, unit: str = "items"
    ) -> Iterator[AbstractProgressScope]:
        """Ignore notifications without creating resources or worker threads."""
        yield NullProgressScope()
