"""Read execution history without creating a database or history table."""

from collections.abc import Iterator
from contextlib import contextmanager

from typing_extensions import override

from pysatl_experiment.persistence.abstract_execution_history_reader_factory import (
    AbstractExecutionHistoryReaderFactory,
)
from pysatl_experiment.persistence.abstract_experiment_execution_reader import AbstractExperimentExecutionReader
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_execution_dao import (
    SQLAlchemyExperimentExecutionDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_inspection_session_factory import (
    SQLAlchemyInspectionSessionFactory,
)


class SQLAlchemyExecutionHistoryReaderFactory(AbstractExecutionHistoryReaderFactory):
    """Use independent, short-lived sessions for management commands."""

    @override
    @contextmanager
    def open(self, connection: str) -> Iterator[AbstractExperimentExecutionReader]:
        """Return detached history records from an existing schema."""
        with SQLAlchemyInspectionSessionFactory().open(connection) as sessions:
            yield SQLAlchemyExperimentExecutionDAO(sessions, missing_tables_empty=True)
