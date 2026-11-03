"""Isolated planning inputs and paginated key-only DAO doubles."""

from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from pysatl_experiment.factory import PysatlSampleGeneratorFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO, AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models import DataBatch, GeneratedSampleKey, TimeComplexityResultKey
from pysatl_experiment.persistence.queries import GeneratedSampleQuery, TimeComplexityResultQuery
from pysatl_experiment.service.planning import (
    ConfigurationTimeComplexityIdentityService,
    ResolvedTimeComplexityIdentityService,
)
from pysatl_experiment.types.configuration import TimeComplexityExperimentConfig

from .support import SavedKeys


@pytest.fixture
def saved() -> SavedKeys:
    return SavedKeys()


@pytest.fixture
def identities() -> ConfigurationTimeComplexityIdentityService:
    return ResolvedTimeComplexityIdentityService(
        PysatlSampleGeneratorFactory(),
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test-host-v1",
    )


@pytest.fixture
def config(tmp_path: Path) -> TimeComplexityExperimentConfig:
    return TimeComplexityExperimentConfig.model_validate(
        {
            "experiment_name": "timing",
            "storage_connection": "sqlite:///:memory:",
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 4, "sample_sizes": [2]},
            "scenarios": [
                {
                    "name": "normal",
                    "distribution": {"distribution_type": "normal", "distribution_params": {"mean": 0.0, "var": 1.0}},
                    "criteria": [{"criterion_code": "SW"}],
                }
            ],
            "execute": {
                "measurement": {"mode": "single_call", "process_runs": 2, "repeats_per_sample": 2},
                "read_batch_size": 2,
                "write_batch_size": 3,
            },
            "reports": [
                {"template_path": tmp_path / "a.html", "results_path": tmp_path / "reports"},
                {"template_path": tmp_path / "b.html", "results_path": tmp_path / "reports"},
            ],
        }
    )


def matches_sample(key: GeneratedSampleKey, query: GeneratedSampleQuery) -> bool:
    """Select fixture keys using the public query semantics."""
    return (
        key.experiment_name == query.experiment_name
        and (query.series_id is None or key.series_id == query.series_id)
        and (query.sample_size is None or key.sample_size == query.sample_size)
        and (query.sample_index_start is None or key.sample_index >= query.sample_index_start)
        and (query.sample_index_stop is None or key.sample_index < query.sample_index_stop)
    )


@pytest.fixture
def sample_dao(saved: SavedKeys) -> MagicMock:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True, spec_set=True)

    def read_keys(
        query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSampleKey]:
        selected = [key for key in saved.samples if matches_sample(key, query)]
        start = int(cursor) if cursor is not None else 0
        stop = start + min(limit, 1)
        return DataBatch(tuple(selected[start:stop]), str(stop) if stop < len(selected) else None)

    dao.read_keys_batch.side_effect = read_keys
    for method in (dao.read_batch, dao.count, dao.write_batch, dao.delete):
        method.side_effect = AssertionError("Planning must only read keys")
    return dao


@pytest.fixture
def result_dao(saved: SavedKeys) -> MagicMock:
    dao = create_autospec(AbstractTimeComplexityResultDAO, instance=True, spec_set=True)

    def read_keys(
        query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResultKey]:
        selected = [
            key
            for key in saved.results
            if matches_sample(key.sample_key, query.samples)
            and (query.criterion_id is None or key.criterion_id == query.criterion_id)
            and (query.measurement_id is None or key.measurement_id == query.measurement_id)
            and (query.process_run is None or key.process_run == query.process_run)
            and (query.repeat_index is None or key.repeat_index == query.repeat_index)
        ]
        start = int(cursor) if cursor is not None else 0
        stop = start + min(limit, 1)
        return DataBatch(tuple(selected[start:stop]), str(stop) if stop < len(selected) else None)

    dao.read_keys_batch.side_effect = read_keys
    for method in (dao.read_batch, dao.count, dao.write_batch, dao.delete):
        method.side_effect = AssertionError("Planning must only read keys")
    return dao


@pytest.fixture
def sample_keys(
    config: TimeComplexityExperimentConfig, identities: ConfigurationTimeComplexityIdentityService
) -> list[GeneratedSampleKey]:
    series_id = identities.create_series_id(config.scenarios[0].distribution, config.generate.seed)
    return [GeneratedSampleKey(config.experiment_name, series_id, 2, index) for index in range(4)]


@pytest.fixture
def result_keys(
    config: TimeComplexityExperimentConfig,
    identities: ConfigurationTimeComplexityIdentityService,
    sample_keys: list[GeneratedSampleKey],
) -> list[TimeComplexityResultKey]:
    criterion_id = identities.create_criterion_id("normal", config.scenarios[0].criteria[0])
    measurement_id = identities.create_measurement_id(config.execute.measurement)
    return [
        TimeComplexityResultKey(sample, criterion_id, measurement_id, process_run, repeat)
        for sample in sample_keys
        for process_run in range(2)
        for repeat in range(2)
    ]
