"""Open existing storage for inspection without initializing persistent state."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Table
from sqlalchemy.engine import make_url

from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_schema_manager import SQLAlchemySchemaManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyInspectionSessionFactory:
    """Use SQLite read-only file access and an empty transient DB for absent files.

    No schema, directories, identity claims, or history entries are created.
    Server databases must already exist; connection failures propagate.
    """

    def validate(self, connection: str, tables: Sequence[Table] = ()) -> None:
        """Reject incompatible storage before changing a registry entry."""
        with self.open(connection, tables=tables):
            return

    @contextmanager
    def open(self, connection: str, *, tables: Sequence[Table] = ()) -> Iterator[SQLAlchemySessionManager]:
        """Acquire sessions for SELECT-only consumers and release their engine."""
        url = make_url(connection)
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            path = Path(url.database)
            if not path.exists():
                url = make_url("sqlite://")
            else:
                url = url.set(database=path.resolve().as_uri(), query={**url.query, "mode": "ro", "uri": "true"})
        sessions = SQLAlchemySessionManager(url)
        try:
            SQLAlchemySchemaManager(sessions, tables).validate_schema()
            yield sessions
        finally:
            sessions.close()
