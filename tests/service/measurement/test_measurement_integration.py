"""Actual generation, isolated timing, persistence, and gap recovery in SQLite."""

from pathlib import Path

import pytest

from pysatl_experiment.factory import (
    PysatlCriterionFactory,
    PysatlSampleGeneratorFactory,
    TimeComplexityExperimentFactory,
)
from pysatl_experiment.persistence.queries import (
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
from pysatl_experiment.types.configuration import TimeComplexityExperimentConfig
from pysatl_experiment.types.planning import TimeComplexityMeasurementTask


@pytest.mark.parametrize("mode", ["single_call", "calibrated_loop"])
def test_generated_samples_are_measured_reused_and_recovered(tmp_path: Path, mode: str) -> None:
    url = f"sqlite:///{tmp_path / 'experiment.sqlite'}"
    protocol: dict[str, str | int] = {
        "mode": mode,
        "warmup_calls": 1,
        "process_runs": 2,
        "repeats_per_sample": 2,
        "order_window_size": 2,
    }
    if mode == "calibrated_loop":
        protocol["target_block_duration_ms"] = 1
    config = TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "experiment",
            "storage_connection": url,
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 3, "sample_sizes": [8]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal"},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {"measurement": protocol, "read_batch_size": 2, "write_batch_size": 2},
            "reports": [],
        }
    )
    sessions = SQLAlchemySessionManager(url)
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        samples = SQLAlchemyGeneratedSampleDAO(sessions)
        results = SQLAlchemyTimeComplexityResultDAO(sessions)
        generators = PysatlSampleGeneratorFactory()
        criteria = PysatlCriterionFactory()
        identities = ResolvedTimeComplexityIdentityService(
            generators, criterion_factory=criteria, measurement_environment="integration-test"
        )
        factory = TimeComplexityExperimentFactory(
            sample_dao=samples,
            result_dao=results,
            generator_factory=generators,
            criterion_factory=criteria,
            identity_service=identities,
        )
        planner = factory.create_planner(config)
        steps = factory.create_steps(config)
        for item in planner.plan(config).items:
            steps[item.step_id].execute(item.task)
        query = TimeComplexityResultQuery(samples=GeneratedSampleQuery(experiment_name="experiment"))
        stored = results.read_batch(query).items
        assert len(stored) == 12
        assert all(record.elapsed_ns >= 0 and record.calls_count >= 1 for record in stored)
        if mode == "single_call":
            assert {record.calls_count for record in stored} == {1}
        assert planner.plan(config).items == ()
        missing = stored[3]
        key = missing.key
        scope = TimeComplexityResultQuery(
            samples=GeneratedSampleQuery(
                experiment_name=key.sample_key.experiment_name,
                series_id=key.sample_key.series_id,
                sample_size=key.sample_key.sample_size,
                sample_index_start=key.sample_key.sample_index,
                sample_index_stop=key.sample_key.sample_index + 1,
            ),
            criterion_id=key.criterion_id,
            measurement_id=key.measurement_id,
            process_run=key.process_run,
            repeat_index=key.repeat_index,
        )
        assert results.delete(TimeComplexityResultDeleteScope(scope)) == 1
        recovery = planner.plan(config)
        assert len(recovery.items) == 1
        assert isinstance(recovery.items[0].task, TimeComplexityMeasurementTask)
        steps[recovery.items[0].step_id].execute(recovery.items[0].task)
        assert results.count(query) == 12
        for original in stored:
            if original.key != missing.key:
                assert original in results.read_batch(query).items
        assert planner.plan(config).items == ()
    finally:
        sessions.close()
