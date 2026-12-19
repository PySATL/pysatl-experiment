"""Ordered work prepared for an experiment run."""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from types import TracebackType

from typing_extensions import Self

from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.step_status import StepStatus


AtomicScope = Callable[[], AbstractContextManager[None]]


def _release_nothing() -> None:
    pass


@dataclass(frozen=True)
class ExperimentPlan:
    """Keep tasks in execution order, including repeated uses of a step.

    Items describe work without containing samples or results. Dependency
    metadata can extend this representation when execution requires it.
    """

    items: Sequence[ExperimentPlanItem] = ()
    release: Callable[[], None] = field(default=_release_nothing, repr=False, compare=False)

    on_step: Callable[[int, str, StepStatus, int, int], None] | None = field(default=None, repr=False, compare=False)

    atomic_prefix: int = 0
    atomic: AtomicScope = field(default=nullcontext, repr=False, compare=False)

    def close(self) -> None:
        """Invoke the optional resource release callback."""
        self.release()

    def __enter__(self) -> Self:
        """Keep the prepared task snapshot available during execution."""
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Invoke resource cleanup even when execution or inspection fails."""
        self.close()
