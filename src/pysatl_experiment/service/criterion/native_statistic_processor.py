"""Evaluate a native statistic on an isolated sample operation."""

from math import isfinite

from pysatl_criterion.statistics.goodness_of_fit.goodness_of_fit_statistic import AbstractGoodnessOfFitStatistic
from typing_extensions import override

from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.service.abstract_item_processor import AbstractItemProcessor


class NativeStatisticProcessor(AbstractItemProcessor[GeneratedSample, float]):
    """Adapt native criterion evaluation to bounded batch processing."""

    def __init__(self, statistic: AbstractGoodnessOfFitStatistic) -> None:
        self._statistic = statistic

    @override
    def process(self, item: GeneratedSample) -> float:
        """Delegate to the native criterion using read-only sample observations."""
        value = float(self._statistic.execute_statistic(item.sample.values))
        if not isfinite(value):
            raise ValueError("Criterion statistic must be finite")
        return value
