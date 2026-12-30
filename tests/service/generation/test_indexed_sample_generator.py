"""Index-addressed generation independent of order, batches, and workers."""

import pickle
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Literal, cast

import numpy as np
import pytest
from typing_extensions import override

from pysatl_experiment.factory import PysatlSampleGeneratorFactory
from pysatl_experiment.parallel import Scheduler, no_context
from pysatl_experiment.service import AbstractItemProcessor
from pysatl_experiment.service.batch import BatchRunner, DbBatchItemWriter, IterableItemReader
from pysatl_experiment.service.generation import IndexedSampleGenerator
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import DistributionConfig


@pytest.fixture
def generator() -> IndexedSampleGenerator:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    return IndexedSampleGenerator(factory.create(spec), spec, 42)


@dataclass
class GenerateByIndex(AbstractItemProcessor[int, tuple[int, Sample]]):
    generator: IndexedSampleGenerator

    @override
    def process(self, item: int) -> tuple[int, Sample]:
        return item, self.generator.generate(16, item)


def test_gap_recovery_and_call_order_do_not_change_samples(generator: IndexedSampleGenerator) -> None:
    reference = {index: generator.generate(16, index) for index in range(8)}
    recovered = {index: generator.generate(16, index) for index in (6, 0, 3, 1, 7, 5, 4, 2)}
    assert recovered == reference
    assert reference[0] != reference[1]
    generator.generate(100, 0)
    assert generator.generate(16, 0) == reference[0]


@pytest.mark.parametrize("mode", ["sequential", "thread", "process"])
@pytest.mark.parametrize("batch_size", [1, 3])
def test_batch_size_and_worker_execution_preserve_observations(
    generator: IndexedSampleGenerator, mode: Literal["sequential", "thread", "process"], batch_size: int
) -> None:
    expected = {index: generator.generate(16, index) for index in range(5)}
    batches: list[Sequence[tuple[int, Sample]]] = []
    writer = DbBatchItemWriter(batches.append)

    def indices() -> Iterator[int]:
        yield from (4, 0, 2, 1, 3)

    if mode == "sequential":
        BatchRunner(write_batch_size=batch_size).run(
            IterableItemReader(indices()), writer, processor=GenerateByIndex(generator)
        )
    else:
        with Scheduler(2, no_context, backend=mode, max_pending=2) as scheduler:
            BatchRunner(scheduler, write_batch_size=batch_size).run(
                IterableItemReader(indices()), writer, processor=GenerateByIndex(generator)
            )
    actual = {index: sample for batch in batches for index, sample in batch}
    assert actual == expected
    assert len(actual) == 5
    assert all(not sample.values.flags.writeable for sample in actual.values())
    assert all(len(batch) <= batch_size for batch in batches)


def test_seed_parameters_and_revisions_affect_series_identity() -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    original = IndexedSampleGenerator.series_id_for(spec, 42)
    assert IndexedSampleGenerator.series_id_for(spec, 43) != original
    assert IndexedSampleGenerator.series_id_for(replace(spec, implementation_revision="other-version"), 42) != original
    other = factory.resolve(DistributionConfig(distribution_type="normal", distribution_params={"mean": 1.0}))
    assert IndexedSampleGenerator.series_id_for(other, 42) != original


def test_generation_does_not_change_global_numpy_random_state(generator: IndexedSampleGenerator) -> None:
    before = pickle.dumps(np.random.get_state())
    generator.generate(16, 0)
    assert pickle.dumps(np.random.get_state()) == before


@pytest.mark.parametrize("size,index", [(0, 0), (4, -1), (True, 0), (4, False), (1.5, 0)])
def test_invalid_dimensions_are_rejected(generator: IndexedSampleGenerator, size: int | float, index: int) -> None:
    with pytest.raises(ValueError):
        generator.generate(cast(int, size), index)


@pytest.mark.parametrize("seed", [-1, True, 1.5])
def test_invalid_seeds_are_rejected(seed: int | float) -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    with pytest.raises(ValueError, match="seed"):
        IndexedSampleGenerator(factory.create(spec), spec, cast(int, seed))


def test_purpose_separates_series_and_observations() -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    purposes = ("", "calibration", "evaluation", "measurement", "bahadur_null", "custom")
    sources = [IndexedSampleGenerator(factory.create(spec), spec, 42, purpose=purpose) for purpose in purposes]
    assert len({source.series_id for source in sources}) == len(purposes)
    draws = {source.generate(16, 0).values.tobytes() for source in sources}
    assert len(draws) == len(purposes)
    seed = IndexedSampleGenerator.monte_carlo_seed(spec, 42, 16)
    assert seed != IndexedSampleGenerator.monte_carlo_seed(spec, 42, 32)
    assert factory.create(spec).generate(16, np.random.default_rng(seed)).values.tobytes() not in draws
