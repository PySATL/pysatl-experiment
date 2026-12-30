"""Atomic cleanup of registered experiment-owned tables without loading their rows."""

from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import Table, delete, inspect, select
from sqlalchemy.engine import make_url
from typing_extensions import override

from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_inspection_session_factory import (
    SQLAlchemyInspectionSessionFactory,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_schema_manager import SQLAlchemySchemaManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyExperimentDeletionDAO(AbstractExperimentDeletionDAO):
    """Delete only registered owned tables, preserving database files and shared catalogs.

    Table registrations are supplied by composition so extensions can add owned
    data without changing the generic deletion mechanism. Each table must have
    an experiment_name column; the identity table is registered last.
    """

    def __init__(self, tables: Sequence[Table], *, identity_table: Table | None = None) -> None:
        self._tables = tuple(tables)
        self._identity_table = identity_table
        if any("experiment_name" not in table.c for table in self._tables):
            raise ValueError("Experiment-owned tables require an experiment_name column")

    @override
    def validate(self, registration: ExperimentRegistration) -> None:
        """Check compatibility before entering the retryable deletion state."""
        SQLAlchemyInspectionSessionFactory().validate(registration.storage_connection, self._tables)

    @override
    def delete(self, registration: ExperimentRegistration) -> None:
        """Delete owned records in one transaction, including interrupted-run checkpoints."""
        url = make_url(registration.storage_connection)
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            if not Path(url.database).is_file():
                return
        sessions = SQLAlchemySessionManager(url)
        try:
            with sessions.transaction() as session:
                SQLAlchemySchemaManager.check_connection(session.connection(), self._tables)
                inspector = inspect(session.connection())
                identity = self._identity_table
                if identity is not None and inspector.has_table(identity.name, schema=identity.schema):
                    kind = session.execute(
                        select(identity.c.experiment_type).where(
                            identity.c.experiment_name == registration.experiment_name
                        )
                    ).scalar_one_or_none()
                    if kind is not None and kind != registration.experiment_type:
                        raise ValueError("Database experiment kind does not match the confirmed registration")
                for table in self._tables:
                    if inspector.has_table(table.name, schema=table.schema):
                        session.execute(delete(table).where(table.c.experiment_name == registration.experiment_name))
        finally:
            sessions.close()
