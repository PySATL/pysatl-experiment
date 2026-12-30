"""Prepared generation through batch writing and scoped parallel execution."""

from collections.abc import Sequence
from dataclasses import replace
from threading import get_ident
from typing import Literal
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.exception import GeneratorResolutionError
from pysatl_experiment.exception.task_failures_exceeded_error import TaskFailuresExceededError
from pysatl_experiment.factory import BatchRunnerFactory, PysatlSampleGeneratorFactory, TimeComplexityExperimentFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models import GeneratedSample, GeneratedSampleKey
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.batch import DbBatchItemWriter
from pysatl_experiment.service.generation import GenerationKeyReader, GenerationStep, IndexedSampleGenerator
from pysatl_experiment.service.generation.sample_generation_processor import SampleGenerationProcessor
from pysatl_experiment.types.configuration import DistributionConfig, TimeComplexityExperimentConfig
from pysatl_experiment.types.planning import ExperimentTask, GenerationTask
from pysatl_experiment.types.task_failure_policy import TaskFailurePolicy


@pytest.fixture
def task() -> GenerationTask:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    query = GeneratedSampleQuery(
        experiment_name="generation",
        series_id=IndexedSampleGenerator.series_id_for(spec, 42),
        sample_size=8,
        sample_index_start=3,
        sample_index_stop=8,
    )
    return GenerationTask(query, spec, 42, write_batch_size=2)


@pytest.mark.parametrize("backend,workers", [("process", 1), ("thread", 2), ("process", 2)])
def test_generation_preserves_keys_observations_and_parent_writer(
    task: GenerationTask, backend: Literal["process", "thread"], workers: int
) -> None:
    factory = PysatlSampleGeneratorFactory()
    indexed = IndexedSampleGenerator(factory.create(task.generator_spec), task.generator_spec, task.seed)
    batches: list[tuple[GeneratedSample, ...]] = []
    owner = get_ident()

    def write(items: Sequence[GeneratedSample]) -> None:
        assert get_ident() == owner
        batches.append(tuple(items))

    step = GenerationStep(factory, DbBatchItemWriter(write), BatchRunnerFactory(backend=backend))
    step.execute(replace(task, parallel_workers=workers))
    assert [len(batch) for batch in batches] == [2, 2, 1]
    records = {record.key.sample_index: record for batch in batches for record in batch}
    assert set(records) == set(range(3, 8))
    for index, record in records.items():
        assert record.key == GeneratedSampleKey("generation", task.samples.series_id or "", 8, index)
        assert record.sample == indexed.generate(8, index)
        assert not record.sample.values.flags.writeable


def test_failed_write_keeps_committed_batches_and_gap_regeneration_is_exact(task: GenerationTask) -> None:
    factory = PysatlSampleGeneratorFactory()
    records: dict[GeneratedSampleKey, GeneratedSample] = {}
    attempts = 0

    def write(items: Sequence[GeneratedSample]) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise RuntimeError("storage unavailable")
        records.update((item.key, item) for item in items)

    step = GenerationStep(factory, DbBatchItemWriter(write), BatchRunnerFactory())
    with pytest.raises(RuntimeError, match="storage unavailable"):
        step.execute(task)
    assert attempts == 2
    assert {key.sample_index for key in records} == {3, 4}
    step.execute(replace(task, samples=replace(task.samples, sample_index_start=5)))
    assert {key.sample_index for key in records} == set(range(3, 8))
    original = next(record for key, record in records.items() if key.sample_index == 6)
    del records[original.key]
    step.execute(replace(task, samples=replace(task.samples, sample_index_start=6, sample_index_stop=7)))
    assert records[original.key] == original


def test_invalid_identity_and_stale_spec_fail_before_writing(task: GenerationTask) -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    step = GenerationStep(PysatlSampleGeneratorFactory(), DbBatchItemWriter(dao.write_batch), BatchRunnerFactory())
    with pytest.raises(GeneratorResolutionError):
        step.execute(replace(task, samples=replace(task.samples, series_id="different")))
    with pytest.raises(GeneratorResolutionError):
        step.execute(replace(task, purpose="another-stream"))
    stale = replace(task.generator_spec, implementation_revision="stale")
    query = replace(task.samples, series_id=IndexedSampleGenerator.series_id_for(stale, task.seed))
    with pytest.raises(GeneratorResolutionError):
        step.execute(replace(task, generator_spec=stale, samples=query))
    with pytest.raises(TypeError, match="GenerationTask"):
        step.execute(ExperimentTask())
    dao.write_batch.assert_not_called()


def test_empty_interval_and_lazy_reader(task: GenerationTask) -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    step = GenerationStep(PysatlSampleGeneratorFactory(), DbBatchItemWriter(dao.write_batch), BatchRunnerFactory())
    step.execute(replace(task, samples=replace(task.samples, sample_index_stop=3)))
    dao.write_batch.assert_not_called()
    reader = GenerationKeyReader(replace(task.samples, sample_index_stop=10**12))
    assert reader.read() == GeneratedSampleKey("generation", task.samples.series_id or "", 8, 3)
    short = GenerationKeyReader(replace(task.samples, sample_index_stop=4))
    assert short.read() is not None
    assert short.read() is None
    assert short.read() is None


@pytest.mark.parametrize("field,value", [("seed", -1), ("write_batch_size", 0), ("parallel_workers", 0)])
def test_task_rejects_invalid_execution_settings(task: GenerationTask, field: str, value: int) -> None:
    with pytest.raises(ValueError, match=field):
        if field == "seed":
            replace(task, seed=value)
        elif field == "write_batch_size":
            replace(task, write_batch_size=value)
        else:
            replace(task, parallel_workers=value)


def test_factory_supplies_generation_with_configured_step_id(task: GenerationTask) -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    config = TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "generation",
            "storage_connection": "sqlite:///:memory:",
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 5, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"measurement": {"mode": "single_call"}},
            "reports": [],
        }
    )
    factory = TimeComplexityExperimentFactory(
        sample_dao=dao, generator_factory=PysatlSampleGeneratorFactory(), criterion_factory=PysatlCriterionFactory()
    )
    factory.create_steps(config)["generate"].execute(task)
    assert sum(len(call.args[0]) for call in dao.write_batch.call_args_list) == 5


@pytest.mark.parametrize("durable", [False, True])
def test_generation_reports_durability_only_for_explicit_commit_writers(task: GenerationTask, durable: bool) -> None:
    from pysatl_experiment.service.progress import AbstractProgressObserver, AbstractProgressScope

    observer = create_autospec(AbstractProgressObserver, instance=True)
    scope = create_autospec(AbstractProgressScope, instance=True)
    observer.open.return_value.__enter__.return_value = scope
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    dao.write_batch.side_effect = [None, RuntimeError("commit failed")]
    with pytest.raises(RuntimeError, match="commit failed"):
        GenerationStep(
            PysatlSampleGeneratorFactory(),
            DbBatchItemWriter(dao.write_batch),
            BatchRunnerFactory(),
            progress=observer,
            durable_writes=durable,
        ).execute(task)
    observer.open.assert_called_once_with("Generation", total=5, unit="samples")
    assert scope.advance.call_count == 4
    if durable:
        scope.persisted.assert_called_once_with(2)
    else:
        scope.persisted.assert_not_called()


@pytest.mark.parametrize("workers", [1, 2])
def test_generation_respects_isolation_threshold(
    task: GenerationTask, workers: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = SampleGenerationProcessor.process

    def flaky(self: SampleGenerationProcessor, item: GeneratedSampleKey) -> GeneratedSample:
        if item.sample_index == 4:
            raise ValueError("bad sample")
        return original(self, item)

    monkeypatch.setattr(SampleGenerationProcessor, "process", flaky)
    records: list[GeneratedSample] = []
    step = GenerationStep(
        PysatlSampleGeneratorFactory(), DbBatchItemWriter(records.extend), BatchRunnerFactory(backend="thread")
    )
    isolated = replace(
        task,
        samples=replace(task.samples, sample_index_stop=13),
        parallel_workers=workers,
        failure_policy=TaskFailurePolicy.ISOLATE,
        failure_threshold=0.1,
    )
    step.execute(isolated)
    assert sorted(record.key.sample_index for record in records) == [3, *range(5, 13)]
    with pytest.raises(TaskFailuresExceededError):
        step.execute(replace(isolated, failure_threshold=0.09))
