"""Acquire history storage before experiment component initialization."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

from sqlalchemy import Table
from sqlalchemy.engine import make_url

from pysatl_experiment.persistence.abstract_experiment_execution_dao import AbstractExperimentExecutionDAO
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_execution_dao import (
    SQLAlchemyExperimentExecutionDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_schema_manager import SQLAlchemySchemaManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyExecutionHistoryFactory:
    """Own independent history sessions through runtime acquisition and disposal."""

    @contextmanager
    def open(self, storage_connection: str) -> Iterator[AbstractExperimentExecutionDAO]:
        """Create only the history tables before the attempt starts."""
        url = make_url(storage_connection)
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        sessions = SQLAlchemySessionManager(url)
        try:
            SQLAlchemySchemaManager(
                sessions,
                tables=[
                    cast(Table, ExecutionScopeORM.__table__),
                    cast(Table, ExecutionStepORM.__table__),
                    cast(Table, ExperimentExecutionORM.__table__),
                ],
            ).create_schema()
            yield SQLAlchemyExperimentExecutionDAO(sessions)
        finally:
            sessions.close()
