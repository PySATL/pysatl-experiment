"""Version experiment storage independently of registry and catalog tables."""

from collections.abc import Sequence
from functools import cache
from pathlib import Path
from threading import Lock

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Table, inspect
from sqlalchemy.schema import sort_tables
from typing_extensions import override

from pysatl_experiment.persistence.abstract_schema_manager import AbstractSchemaManager
from pysatl_experiment.persistence.sqlalchemy.models.experiment_registration_orm import ExperimentRegistrationORM
from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


# Alembic installs process-wide context and operations proxies during upgrade.
_migration_lock = Lock()


def _config() -> Config:
    config = Config()
    location = Path(__file__).with_name("migrations")
    config.set_main_option("script_location", str(location).replace("%", "%%"))
    return config


@cache
def _head() -> str:
    head = ScriptDirectory.from_config(_config()).get_current_head()
    if head is None:
        raise RuntimeError("Missing packaged experiment schema revision")
    return head


def _experiment_tables() -> tuple[Table, ...]:
    return tuple(t for t in ORMBase.metadata.tables.values() if t is not ExperimentRegistrationORM.__table__)


class SQLAlchemySchemaManager(AbstractSchemaManager):
    """Apply the baseline once and lazily add tables declared by providers."""

    def __init__(self, sessions: SQLAlchemySessionManager, tables: Sequence[Table] | None = None) -> None:
        self._sessions = sessions
        self._tables = tuple(tables) if tables is not None else _experiment_tables()

    @override
    def validate_schema(self) -> None:
        """Allow absent storage for inspection without running migrations."""
        with self._sessions.engine.connect() as connection:
            self.check_connection(connection, self._tables)

    @staticmethod
    def check_connection(connection: Connection, tables: Sequence[Table] = ()) -> bool:
        """Return whether the schema is initialized, refusing incompatible storage."""
        inspector = inspect(connection)
        existing = set(inspector.get_table_names())
        known = {table.name: table for table in (*_experiment_tables(), *tables) if table.schema is None}
        present = existing.intersection(known)
        if "labelled_sample" in existing or ("alembic_version" not in existing and present):
            raise ValueError(
                "Incompatible experiment database schema. Pre-release databases cannot be upgraded. "
                "Use a new experiment database and keep the original for export."
            )
        if "alembic_version" not in existing:
            return False
        heads = MigrationContext.configure(connection).get_current_heads()
        if heads != (_head(),):
            raise ValueError(f"Incompatible experiment database revision {heads!r}. Expected {_head()!r}.")
        if present:
            columns = inspector.get_multi_columns(filter_names=sorted(present))
            for name in present:
                actual = {column["name"] for column in columns.get((None, name), ())}
                if not set(known[name].columns.keys()).issubset(actual):
                    raise ValueError(f"Incompatible experiment database schema for table {name!r}")
        return True

    @override
    def create_schema(self) -> None:
        """Serialize initialization and commit DDL together with the version marker."""
        with self._sessions.engine.begin() as connection:
            if connection.dialect.name == "sqlite":
                # Legacy sqlite3 transaction mode does not begin a transaction for DDL.
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            elif connection.dialect.name == "postgresql":
                connection.exec_driver_sql(
                    "SELECT pg_advisory_xact_lock(hashtext('pysatl_experiment'), hashtext(current_schema()))"
                )
            if not self.check_connection(connection, self._tables):
                config = _config()
                config.attributes["connection"] = connection
                config.attributes["table_names"] = {t.name for t in self._tables if t.schema is None}
                with _migration_lock:
                    command.upgrade(config, "head")
            # A later provider can require additional tables at the same revision.
            # Extensions may declare tables on their own MetaData.
            for table in sort_tables(self._tables):
                table.create(connection, checkfirst=True)
