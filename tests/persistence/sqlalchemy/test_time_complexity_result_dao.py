"""SQLite integration checks for raw timing persistence and planning."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from pysatl_experiment.factory import PysatlSampleGeneratorFactory, TimeComplexityExperimentFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.persistence.models import (
    GeneratedSample,
    GeneratedSampleKey,
    TimeComplexityResult,
    TimeComplexityResultKey,
)
from pysatl_experiment.persistence.queries import (
    GeneratedSampleDeleteScope,
    GeneratedSampleQuery,
    TimeComplexityResultDeleteScope,
    TimeComplexityResultQuery,
)
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemySchemaManager,
    SQLAlchemySessionManager,
    SQLAlchemyTimeComplexityResultDAO,
)
from pysatl_experiment.service.planning import ResolvedTimeComplexityIdentityService
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import TimeComplexityExperimentConfig
from pysatl_experiment.types.planning import TimeComplexityMeasurementTask


@pytest.fixture
def sessions() -> Iterator[SQLAlchemySessionManager]:
    manager = SQLAlchemySessionManager("sqlite:///:memory:")
    SQLAlchemySchemaManager(manager).create_schema()
    try:
        yield manager
    finally:
        manager.close()


def result(index: int = 0) -> TimeComplexityResult:
    return TimeComplexityResult(
        TimeComplexityResultKey(
            GeneratedSampleKey("experiment", "series", 2, index),
            "criterion",
            "protocol",
            0,
            0,
        ),
        elapsed_ns=123,
        calls_count=2,
    )


def query() -> TimeComplexityResultQuery:
    return TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="experiment"))


def test_composite_key_pagination_and_file_reopen(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'timing.sqlite'}"
    manager = SQLAlchemySessionManager(url)
    SQLAlchemySchemaManager(manager).create_schema()
    dao = SQLAlchemyTimeComplexityResultDAO(manager)
    base = result()
    records = [
        replace(base, key=replace(base.key, criterion_id=c, measurement_id=m, process_run=p, repeat_index=r))
        for c in ("a", "b")
        for m in ("x", "y")
        for p in (0, 1)
        for r in (0, 1)
    ]
    dao.write_batch(list(reversed(records)))
    manager.close()
    manager = SQLAlchemySessionManager(url)
    dao = SQLAlchemyTimeComplexityResultDAO(manager)
    actual: list[TimeComplexityResult] = []
    cursor = None
    while True:
        page = dao.read_batch(query(), cursor=cursor, limit=3 if cursor is None else 2)
        actual.extend(page.items)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert actual == records
    keys = dao.read_keys_batch(query(), limit=3)
    assert keys.items == tuple(record.key for record in records[:3])
    assert dao.read_keys_batch(query(), cursor=keys.next_cursor, limit=100).items == tuple(
        record.key for record in records[3:]
    )
    assert dao.count(query()) == 16
    SQLAlchemySchemaManager(manager).create_schema()
    assert dao.count(query()) == 16
    manager.close()


@pytest.mark.parametrize("change_calls", [False, True])
def test_conflict_rolls_back_entire_batch(sessions: SQLAlchemySessionManager, change_calls: bool) -> None:
    dao = SQLAlchemyTimeComplexityResultDAO(sessions)
    original = result()
    conflict = replace(original, calls_count=3) if change_calls else replace(original, elapsed_ns=124)
    with pytest.raises(ValueError, match="Conflicting"):
        dao.write_batch([original, result(1), conflict])
    assert dao.count(query()) == 0
    dao.write_batch([original, original])
    dao.write_batch([original])
    dao.write_batch([])
    with pytest.raises(ValueError):
        dao.write_batch([result(1), conflict])
    assert dao.read_batch(query()).items == (original,)


def test_filters_and_deletion_leave_samples_and_other_results(sessions: SQLAlchemySessionManager) -> None:
    dao = SQLAlchemyTimeComplexityResultDAO(sessions)
    samples = SQLAlchemyGeneratedSampleDAO(sessions)
    original = result()
    samples.write_batch([GeneratedSample(original.key.sample_key, Sample(np.array([1.0, 2.0])))])
    records = [
        original,
        result(1),
        replace(original, key=replace(original.key, criterion_id="other")),
        replace(
            original, key=replace(original.key, sample_key=replace(original.key.sample_key, experiment_name="other"))
        ),
    ]
    dao.write_batch(records)
    selected = replace(
        query(),
        samples=replace(query().samples, series_id="series", sample_size=2, sample_index_start=0, sample_index_stop=1),
        criterion_id="criterion",
        measurement_id="protocol",
        process_run=0,
        repeat_index=0,
    )
    assert dao.read_batch(selected).items == (original,)
    assert dao.delete(TimeComplexityResultDeleteScope(selected)) == 1
    assert dao.delete(TimeComplexityResultDeleteScope(selected)) == 0
    assert dao.count(query()) == 2
    assert samples.count(query().samples) == 1
    samples.delete(GeneratedSampleDeleteScope(query().samples))
    assert dao.count(query()) == 2
    assert dao.count(replace(query(), samples=GeneratedSampleQuery(experiment_name="other"))) == 1
    for changed in (
        replace(selected, criterion_id="missing"),
        replace(selected, measurement_id="missing"),
        replace(selected, process_run=1),
        replace(selected, repeat_index=1),
        replace(selected, samples=replace(selected.samples, series_id="missing")),
        replace(selected, samples=replace(selected.samples, sample_size=3)),
    ):
        assert dao.count(changed) == 0


def test_cursors_and_limits_are_validated(sessions: SQLAlchemySessionManager) -> None:
    dao = SQLAlchemyTimeComplexityResultDAO(sessions)
    dao.write_batch([result(), result(1)])
    cursor = dao.read_keys_batch(query(), limit=1).next_cursor
    assert cursor is not None
    with pytest.raises(ValueError):
        dao.read_batch(query(), cursor=cursor)
    with pytest.raises(ValueError):
        dao.read_keys_batch(replace(query(), criterion_id="other"), cursor=cursor)
    for invalid in ("", "!", "e30=", "W10=", "bnVsbA=="):
        with pytest.raises(ValueError):
            dao.read_keys_batch(query(), cursor=invalid)
    for limit in (0, -1, True):
        with pytest.raises(ValueError):
            dao.read_batch(query(), limit=limit)
    assert dao.read_keys_batch(replace(query(), samples=replace(query().samples, sample_index_stop=0))).items == ()


def test_planner_reuses_saved_measurements_and_recovers_one_repeat(sessions: SQLAlchemySessionManager) -> None:
    samples = SQLAlchemyGeneratedSampleDAO(sessions)
    results = SQLAlchemyTimeComplexityResultDAO(sessions)
    generators = PysatlSampleGeneratorFactory()
    identities = ResolvedTimeComplexityIdentityService(
        generators,
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test",
    )
    config = TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "experiment",
            "storage_connection": "sqlite:///:memory:",
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 2, "sample_sizes": [2]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"measurement": {"mode": "single_call", "process_runs": 2, "repeats_per_sample": 2}},
            "reports": [],
        }
    )
    factory = TimeComplexityExperimentFactory(
        sample_dao=samples,
        result_dao=results,
        identity_service=identities,
        generator_factory=generators,
        criterion_factory=PysatlCriterionFactory(),
    )
    planner = factory.create_planner(config)
    records: list[TimeComplexityResult] = []
    for item in planner.plan(config).items:
        if isinstance(item.task, TimeComplexityMeasurementTask):
            for assignment in item.task.assignments:
                selection = assignment.results
                assert selection.samples.series_id is not None
                assert selection.criterion_id is not None and selection.measurement_id is not None
                assert selection.process_run is not None and selection.repeat_index is not None
                for index in range(2):
                    key = TimeComplexityResultKey(
                        GeneratedSampleKey("experiment", selection.samples.series_id, 2, index),
                        selection.criterion_id,
                        selection.measurement_id,
                        selection.process_run,
                        selection.repeat_index,
                    )
                    records.append(TimeComplexityResult(key, 100, 1))
    results.write_batch(records)
    assert len(records) == 8
    assert not any(isinstance(item.task, TimeComplexityMeasurementTask) for item in planner.plan(config).items)
    missing = records[0].key
    scope = TimeComplexityResultQuery(
        samples=GeneratedSampleQuery(
            experiment_name="experiment",
            series_id=missing.sample_key.series_id,
            sample_size=2,
            sample_index_start=0,
            sample_index_stop=1,
        ),
        criterion_id=missing.criterion_id,
        measurement_id=missing.measurement_id,
        process_run=missing.process_run,
        repeat_index=missing.repeat_index,
    )
    assert results.delete(TimeComplexityResultDeleteScope(scope)) == 1
    tasks = [item.task for item in planner.plan(config).items if isinstance(item.task, TimeComplexityMeasurementTask)]
    assert len(tasks) == 1 and isinstance(tasks[0], TimeComplexityMeasurementTask)
    assert len(tasks[0].assignments) == 1
    assert tasks[0].assignments[0].results == scope
