"""Calculate transient scalar values through the criterion abstraction."""

from __future__ import annotations

from math import isfinite
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory


class CriterionStatisticProcessor(AbstractItemProcessor[GeneratedSample, float]):
    """Create an isolated criterion per sample without persisting intermediate values."""

    def __init__(self, factory: AbstractCriterionFactory, spec: ResolvedCriterionSpec) -> None:
        self._factory, self._spec = factory, spec

    @override
    def process(self, item: GeneratedSample) -> float:
        """Delegate statistical calculation to the configured criterion."""
        value = float(self._factory.create(self._spec).execute_statistic(item.sample))
        if not isfinite(value):
            raise ValueError("Criterion statistic must be finite")
        return value
