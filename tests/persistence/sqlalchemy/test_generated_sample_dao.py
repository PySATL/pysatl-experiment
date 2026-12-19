"""Real SQLite transactions, detached pages, and portable sample encoding."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import inspect

from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.persistence.models import GeneratedSample, GeneratedSampleKey
from pysatl_experiment.persistence.queries import GeneratedSampleDeleteScope, GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import (
    SampleBinaryCodec,
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
)
from pysatl_experiment.types import Sample


def record(index: int, *, series: str = "series", experiment: str = "experiment") -> GeneratedSample:
    return GeneratedSample(
        GeneratedSampleKey(experiment, series, 2, index), Sample(np.array([index, index + 0.5], dtype=np.float64))
    )


def test_file_reopen_and_scoped_pagination(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'samples.sqlite'}"
    sessions = SQLAlchemySessionManager(url)
    assert not (tmp_path / "samples.sqlite").exists()
    SQLAlchemySchemaManager(sessions).create_schema()
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    values = [record(i, series=s) for s in ("a", "b") for i in range(5)]
    dao.write_batch(list(reversed(values)))
    dao.write_batch([record(0, experiment="other")])
    sessions.close()
    sessions = SQLAlchemySessionManager(url)
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    query = GeneratedSampleQuery(experiment_name="experiment")
    assert dao.count(query) == 10
    cursor = None
    observed: list[GeneratedSample] = []
    while True:
        page = dao.read_batch(query, cursor=cursor, limit=3)
        observed.extend(page.items)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert observed == values
    assert all(not item.sample.values.flags.writeable for item in observed)
    selected = replace(query, series_id="b", sample_index_start=1, sample_index_stop=4)
    assert dao.count(selected) == 3
    keys = dao.read_keys_batch(selected, limit=2)
    assert [key.sample_index for key in keys.items] == [1, 2]
    assert dao.read_keys_batch(selected, cursor=keys.next_cursor).items == (record(3, series="b").key,)
    assert dao.delete(GeneratedSampleDeleteScope(selected)) == 3
    assert dao.count(query) == 7
    assert dao.count(GeneratedSampleQuery(experiment_name="other")) == 1
    SQLAlchemySchemaManager(sessions).create_schema()
    assert dao.count(query) == 7
    sessions.close()
    with pytest.raises(RuntimeError, match="closed"):
        dao.count(query)


def test_atomicity_and_idempotence_including_conflicts_inside_batch() -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    SQLAlchemySchemaManager(sessions).create_schema()
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    query = GeneratedSampleQuery(experiment_name="experiment")
    original = record(0)
    conflict = replace(original, sample=Sample(np.array([99.0, 100.0])))
    with pytest.raises(ValueError, match="Conflicting"):
        dao.write_batch([original, record(1), conflict])
    assert dao.count(query) == 0
    dao.write_batch([original, original])
    dao.write_batch([original])
    assert dao.count(query) == 1
    with pytest.raises(ValueError):
        dao.write_batch([record(1), conflict])
    assert dao.read_batch(query).items == (original,)
    dao.write_batch([])
    assert dao.delete(GeneratedSampleDeleteScope(query)) == 1
    assert dao.delete(GeneratedSampleDeleteScope(query)) == 0
    sessions.close()


def test_invalid_and_mismatched_cursors_and_limits() -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    SQLAlchemySchemaManager(sessions).create_schema()
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    dao.write_batch([record(0), record(1)])
    query = GeneratedSampleQuery(experiment_name="experiment")
    cursor = dao.read_keys_batch(query, limit=1).next_cursor
    assert cursor is not None
    with pytest.raises(ValueError):
        dao.read_batch(query, cursor=cursor)
    with pytest.raises(ValueError):
        dao.read_keys_batch(replace(query, series_id="different"), cursor=cursor)
    for bad in ("", "!", "e30=", "W10=", "bnVsbA=="):
        with pytest.raises(ValueError):
            dao.read_keys_batch(query, cursor=bad)
    for limit in (0, -1, True):
        with pytest.raises(ValueError):
            dao.read_batch(query, limit=limit)
    assert dao.read_batch(replace(query, sample_index_start=1, sample_index_stop=1)).items == ()
    sessions.close()


def test_codec_format_and_corruption() -> None:
    codec = SampleBinaryCodec()
    sample = Sample(np.array([1.0, -0.0]))
    payload = codec.encode(sample)
    assert payload[5:] == np.array([1.0, -0.0], dtype="<f8").tobytes()
    assert codec.decode(payload, size=2) == sample
    for invalid in (payload[:-1], b"wrong" + payload[5:], b"SATL\x01" + np.array([np.inf, 0.0]).tobytes()):
        with pytest.raises(ValueError):
            codec.decode(invalid, size=2)


def test_construction_does_not_create_schema() -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    SQLAlchemyGeneratedSampleDAO(sessions)
    assert inspect(sessions.engine).get_table_names() == []
    sessions.close()


def test_generation_plan_reuses_reopened_database(tmp_path: Path) -> None:
    from unittest.mock import create_autospec

    from pysatl_experiment.factory import PysatlSampleGeneratorFactory, TimeComplexityExperimentFactory
    from pysatl_experiment.persistence import AbstractTimeComplexityResultDAO
    from pysatl_experiment.persistence.models import DataBatch
    from pysatl_experiment.service.planning import ResolvedTimeComplexityIdentityService
    from pysatl_experiment.types.configuration import TimeComplexityExperimentConfig
    from pysatl_experiment.types.planning import GenerationTask

    url = f"sqlite:///{tmp_path / 'generation.sqlite'}"
    config = TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "experiment",
            "storage_connection": url,
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 5, "sample_sizes": [8], "write_batch_size": 2},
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
    generators = PysatlSampleGeneratorFactory()
    identities = ResolvedTimeComplexityIdentityService(
        generators,
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test",
    )
    results = create_autospec(AbstractTimeComplexityResultDAO, instance=True)
    results.read_keys_batch.return_value = DataBatch(())
    sessions = SQLAlchemySessionManager(url)
    SQLAlchemySchemaManager(sessions).create_schema()
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    factory = TimeComplexityExperimentFactory(
        sample_dao=dao,
        result_dao=results,
        identity_service=identities,
        generator_factory=generators,
        criterion_factory=PysatlCriterionFactory(),
    )
    plan = factory.create_planner(config).plan(config)
    steps = factory.create_steps(config)
    for item in plan.items:
        if isinstance(item.task, GenerationTask):
            steps[item.step_id].execute(item.task)
    query = GeneratedSampleQuery(experiment_name="experiment")
    reference = dao.read_batch(query).items
    assert len(reference) == 5
    sessions.close()
    sessions = SQLAlchemySessionManager(url)
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    factory = TimeComplexityExperimentFactory(
        sample_dao=dao,
        result_dao=results,
        identity_service=identities,
        generator_factory=generators,
        criterion_factory=PysatlCriterionFactory(),
    )
    assert not any(isinstance(item.task, GenerationTask) for item in factory.create_planner(config).plan(config).items)
    missing = reference[2]
    dao.delete(
        GeneratedSampleDeleteScope(
            GeneratedSampleQuery(
                experiment_name="experiment",
                series_id=missing.key.series_id,
                sample_size=missing.key.sample_size,
                sample_index_start=missing.key.sample_index,
                sample_index_stop=missing.key.sample_index + 1,
            )
        )
    )
    recovery = factory.create_planner(config).plan(config)
    steps = factory.create_steps(config)
    tasks = [item for item in recovery.items if isinstance(item.task, GenerationTask)]
    assert len(tasks) == 1
    steps[tasks[0].step_id].execute(tasks[0].task)
    assert dao.read_batch(query).items == reference
    sessions.close()
