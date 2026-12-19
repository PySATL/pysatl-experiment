"""Picklable deterministic criterion and timer doubles."""

import os

from typing_extensions import override

from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.service.abstract_statistic_timer import AbstractStatisticTimer
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import CriterionConfig
from pysatl_experiment.types.criterion import ResolvedCriterionSpec


class CountingCriterion(AbstractCriterion):
    def __init__(self, failure: str = "") -> None:
        self.calls = 0
        self.failure = failure

    @override
    def execute_statistic(self, sample: Sample) -> float:
        if self.failure == "crash":
            os._exit(13)
        if self.failure == "raise":
            raise ValueError("statistic failure")
        self.calls += 1
        return float(sample.size)


class CountingFactory(AbstractCriterionFactory):
    def __init__(self, failure: str = "") -> None:
        self.created: list[CountingCriterion] = []
        self.failure = failure

    @override
    def resolve(self, hypothesis: str, config: CriterionConfig) -> ResolvedCriterionSpec:
        return ResolvedCriterionSpec("test", hypothesis, config.criterion_code, "test.Criterion", "1", "{}")

    @override
    def create(self, spec: ResolvedCriterionSpec) -> AbstractCriterion:
        criterion = CountingCriterion(self.failure)
        self.created.append(criterion)
        return criterion


class LinearTimer(AbstractStatisticTimer):
    def __init__(self, per_call: int = 400_000) -> None:
        self.per_call = per_call
        self.blocks: list[int] = []

    @override
    def measure(self, criterion: AbstractCriterion, sample: Sample, calls_count: int) -> int:
        self.blocks.append(calls_count)
        for _ in range(calls_count):
            criterion.execute_statistic(sample)
        return calls_count * self.per_call


class ProcessIdTimer(AbstractStatisticTimer):
    @override
    def measure(self, criterion: AbstractCriterion, sample: Sample, calls_count: int) -> int:
        criterion.execute_statistic(sample)
        if os.environ.get("OPENBLAS_NUM_THREADS") != "2":
            raise RuntimeError("Thread setting not inherited")
        return os.getpid()
