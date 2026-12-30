"""Validate labelled page requests without opening a database."""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyGeneratedSampleDAO, SQLAlchemySessionManager


def test_invalid_page_requests_do_not_open_sessions() -> None:
    sessions = create_autospec(SQLAlchemySessionManager, instance=True)
    dao = SQLAlchemyGeneratedSampleDAO(sessions)
    query = GeneratedSampleQuery(
        experiment_name="test", series_id="a", sample_size=2, sample_index_start=0, sample_index_stop=3
    )
    for limit in (0, -1, True):
        with pytest.raises(ValueError, match="limit"):
            dao.read_labelled_batch(query, limit=limit)
    with pytest.raises(ValueError, match="bounded"):
        dao.read_labelled_batch(replace(query, series_id=None))
    with pytest.raises(ValueError, match="cursor"):
        dao.read_labelled_batch(query, cursor="invalid!")
    sessions.session.assert_not_called()
