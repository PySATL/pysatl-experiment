"""Shared database fixtures for integration tests."""

import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.fixture
def postgres_connection() -> Iterator[str]:
    """Provide a fresh PostgreSQL schema for each test."""
    configured = os.environ.get("PYSATL_TEST_POSTGRES_URL")
    if configured is None:
        pytest.skip("Set PYSATL_TEST_POSTGRES_URL to run real PostgreSQL checks")
    engine = create_engine(configured)
    schema = f"experiment_test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"})
        yield url.render_as_string(hide_password=False)
    finally:
        try:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        finally:
            engine.dispose()
