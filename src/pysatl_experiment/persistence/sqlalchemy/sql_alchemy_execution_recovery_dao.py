"""Repair owned execution history without initializing missing storage."""

from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from sqlalchemy import case, func, inspect, select, update
from sqlalchemy.engine import CursorResult, make_url
from typing_extensions import override

from pysatl_experiment.persistence.abstract_execution_recovery_dao import AbstractExecutionRecoveryDAO
from pysatl_experiment.persistence.models.execution_recovery_result import ExecutionRecoveryResult
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_schema_manager import SQLAlchemySchemaManager
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyExecutionRecoveryDAO(AbstractExecutionRecoveryDAO):
    """Use the registry lease and conditional writes to protect terminal states."""

    @override
    def recover(
        self, connection: str, name: str, kind: str, scope_id: UUID, recovered_at: datetime
    ) -> ExecutionRecoveryResult:
        """Check the schema and leave attempts without ownership untouched."""
        url = make_url(connection)
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            path = Path(url.database)
            if not path.is_file():
                return ExecutionRecoveryResult()
            url = url.set(database=path.resolve().as_uri(), query={**url.query, "mode": "rw", "uri": "true"})
        sessions = SQLAlchemySessionManager(url)
        try:
            with sessions.transaction() as session:
                SQLAlchemySchemaManager.check_connection(session.connection())
                schema = inspect(session.connection())
                run = ExperimentExecutionORM
                if not schema.has_table(run.__tablename__):
                    return ExecutionRecoveryResult()
                running = (run.experiment_name == name, run.experiment_type == kind, run.status == "running")
                recovered = 0
                if schema.has_table(ExecutionScopeORM.__tablename__):
                    owned = select(ExecutionScopeORM.execution_id).where(
                        ExecutionScopeORM.scope_id == str(scope_id), ExecutionScopeORM.experiment_name == name
                    )
                    # Bound memory and SQL parameter counts even after many interrupted runs.
                    candidates = (
                        select(run.execution_id)
                        .where(*running, run.execution_id.in_(owned))
                        .order_by(run.execution_id)
                        .limit(500)
                    )
                    cursor = ""
                    while ids := session.scalars(candidates.where(run.execution_id > cursor)).all():
                        cursor = ids[-1]
                        result = session.execute(
                            update(run)
                            .where(*running, run.execution_id.in_(ids))
                            .values(
                                status="failed",
                                # Clock skew across hosts must not produce a negative duration.
                                finished_at=case((run.started_at > recovered_at, run.started_at), else_=recovered_at),
                                error="Interrupted execution recovered after release of the original lock. "
                                "Finish time records recovery.",
                            )
                        )
                        if cast(CursorResult[tuple[()]], result).rowcount != len(ids):
                            raise ValueError("Execution status changed during recovery")
                        session.execute(
                            update(ExecutionStepORM)
                            .where(
                                ExecutionStepORM.experiment_name == name,
                                ExecutionStepORM.execution_id.in_(ids),
                                ExecutionStepORM.status == "running",
                            )
                            .values(status="failed")
                        )
                        recovered += len(ids)
                skipped = session.scalar(select(func.count()).select_from(run).where(*running))
                return ExecutionRecoveryResult(recovered, skipped or 0)
        finally:
            sessions.close()
