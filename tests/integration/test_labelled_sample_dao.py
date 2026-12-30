"""Check keyset pagination of detached labelled samples and generation checkpoints."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from pysatl_experiment.factory.provider.generation_only_experiment_provider import GenerationOnlyExperimentProvider
from pysatl_experiment.persistence.models import DataBatch, GeneratedSample, GeneratedSampleKey, LabelledSample
from pysatl_experiment.persistence.queries import GeneratedSampleDeleteScope, GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyGeneratedSampleDAO,
    SQLAlchemySessionManager,
)
from pysatl_experiment.persistence.sqlalchemy.models import GeneratedSampleORM
from pysatl_experiment.types import Sample


def test_labelled_pages_and_checkpoints(tmp_path: Path) -> None:
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'samples.sqlite'}")
    try:
        for table in GenerationOnlyExperimentProvider().owned_tables():
            table.create(sessions.engine)
        dao = SQLAlchemyGeneratedSampleDAO(sessions)
        query = GeneratedSampleQuery(
            experiment_name="test", series_id="a", sample_size=2, sample_index_start=1, sample_index_stop=6
        )
        records = [
            LabelledSample(
                GeneratedSampleKey("test", "a", 2, i), Sample(np.array([1.0, i])), "normal", (("mean", 1.0),), i
            )
            for i in (0, 1, 3, 5, 6)
        ]
        dao.write_batch(list(reversed(records)))
        first = dao.read_labelled_batch(query, limit=1)
        assert first.items == (records[1],)
        assert first.next_cursor is not None
        assert dao.read_labelled_batch(query, cursor=first.next_cursor, limit=2) == DataBatch(tuple(records[2:4]))
        assert dao.read_labelled_batch(replace(query, sample_index_stop=1)) == DataBatch(())
        indices = dao.read_keys_batch(query, limit=2)
        assert indices.items == (records[1].key, records[2].key)
        assert indices.next_cursor is not None
        assert dao.read_keys_batch(query, cursor=indices.next_cursor, limit=2) == DataBatch((records[3].key,))
        with pytest.raises(ValueError, match="cursor"):
            dao.read_labelled_batch(query, cursor=indices.next_cursor)
        with pytest.raises(ValueError, match="cursor"):
            dao.read_keys_batch(query, cursor=first.next_cursor, limit=1)
        with pytest.raises(ValueError, match="cursor"):
            dao.read_batch(query, cursor=first.next_cursor)
        with pytest.raises(ValueError, match="cursor"):
            dao.read_keys_batch(replace(query, labelled_only=True), cursor=indices.next_cursor)
        with pytest.raises(ValueError, match="cursor"):
            dao.read_labelled_batch(replace(query, sample_index_stop=5), cursor=first.next_cursor)
    finally:
        sessions.close()


def test_shared_table_keeps_labelled_operations_scoped() -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    try:
        for table in GenerationOnlyExperimentProvider().owned_tables():
            table.create(sessions.engine)
        assert inspect(sessions.engine).get_table_names() == ["generated_sample"]
        samples = SQLAlchemyGeneratedSampleDAO(sessions)
        query = GeneratedSampleQuery(
            experiment_name="test", series_id="a", sample_size=2, sample_index_start=0, sample_index_stop=2
        )
        sample = Sample(np.array([1.0, 2.0]))
        plain = GeneratedSample(GeneratedSampleKey("test", "a", 2, 0), sample)
        labelled = LabelledSample(GeneratedSampleKey("test", "a", 2, 1), sample, "normal", (), 0)
        samples.write_batch([plain, labelled])
        samples.write_batch([labelled, plain])
        assert samples.read_batch(query).items == (plain, GeneratedSample(labelled.key, sample))
        scoped = replace(query, labelled_only=True)
        assert samples.count(scoped) == 1
        assert samples.read_keys_batch(scoped, limit=1) == DataBatch((labelled.key,))
        assert samples.read_labelled_batch(query, limit=1) == DataBatch((labelled,))
        extra = replace(plain, key=replace(plain.key, sample_index=2))
        for conflict in (
            replace(labelled, distribution_type="uniform"),
            replace(labelled, parameters=(("mean", 1.0),)),
            replace(labelled, sample_seed=1),
            GeneratedSample(labelled.key, sample),
            replace(labelled, key=plain.key),
        ):
            with pytest.raises(ValueError, match="Conflicting"):
                samples.write_batch([extra, conflict])
            assert samples.count(GeneratedSampleQuery(experiment_name="test")) == 2
        assert samples.delete(GeneratedSampleDeleteScope(scoped)) == 1
        assert samples.read_batch(query).items == (plain,)
    finally:
        sessions.close()


@pytest.mark.parametrize("mask", range(1, 7))
def test_shared_table_rejects_partial_labels(mask: int) -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    try:
        for table in GenerationOnlyExperimentProvider().owned_tables():
            table.create(sessions.engine)
        row = GeneratedSampleORM(
            experiment_name="test",
            series_id="a",
            sample_size=2,
            sample_index=0,
            sample_payload=b"payload",
            distribution_type="normal" if mask & 1 else None,
            parameters={} if mask & 2 else None,
            sample_seed=0 if mask & 4 else None,
        )
        with pytest.raises(IntegrityError, match="generated_sample_complete_labels"), sessions.transaction() as session:
            session.add(row)
    finally:
        sessions.close()
