"""Check explicit schema initialization independently of experiment providers."""

from sqlalchemy import inspect

from pysatl_experiment.persistence.sqlalchemy import SQLAlchemySchemaManager, SQLAlchemySessionManager


def test_create_schema_includes_efficiency_result() -> None:
    sessions = SQLAlchemySessionManager("sqlite:///:memory:")
    try:
        SQLAlchemySchemaManager(sessions).create_schema()
        assert inspect(sessions.engine).has_table("efficiency_result")
    finally:
        sessions.close()
