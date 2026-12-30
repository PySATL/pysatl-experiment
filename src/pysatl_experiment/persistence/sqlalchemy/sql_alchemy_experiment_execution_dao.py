"""Independent transactions for durable execution history."""

import base64
import binascii
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import insert, inspect, select, update
from sqlalchemy.engine import CursorResult
from typing_extensions import override

from pysatl_experiment.persistence.abstract_experiment_execution_dao import AbstractExperimentExecutionDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.types.step_status import StepStatus


class SQLAlchemyExperimentExecutionDAO(AbstractExperimentExecutionDAO):
    """Never participate in checkpoint overwrite or rollback of failed computation."""

    def __init__(self, sessions: SQLAlchemySessionManager, *, missing_tables_empty: bool = False) -> None:
        self._sessions = sessions
        self._missing_tables_empty = missing_tables_empty

    @staticmethod
    def _key(execution_id: int) -> str:
        if isinstance(execution_id, bool) or not 0 < execution_id < 2**128:
            raise ValueError("Execution identifier must be a positive UUID integer")
        return f"{execution_id:039d}"

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    @staticmethod
    def _record(row: ExperimentExecutionORM) -> ExperimentExecution:
        return ExperimentExecution(
            int(row.execution_id),
            row.experiment_name,
            row.experiment_type,
            Path(row.source_path),
            row.configuration_json,
            SQLAlchemyExperimentExecutionDAO._utc(row.started_at),
            cast(Literal["running", "succeeded", "failed"], row.status),
            SQLAlchemyExperimentExecutionDAO._utc(row.finished_at) if row.finished_at is not None else None,
            row.error,
            tuple(Path(path) for path in json.loads(row.report_paths_json)),
        )

    @override
    def start(self, execution: ExperimentExecution, *, scope_id: UUID | None = None) -> None:
        """Commit the running record before any planner or step is invoked."""
        if execution.status != "running" or execution.finished_at is not None or execution.error is not None:
            raise ValueError("New execution must be running without a finish time or error")
        with self._sessions.transaction() as session:
            if scope_id is not None:
                session.add(
                    ExecutionScopeORM(
                        execution_id=self._key(execution.execution_id),
                        experiment_name=execution.experiment_name,
                        scope_id=str(scope_id),
                    )
                )
            session.add(
                ExperimentExecutionORM(
                    execution_id=self._key(execution.execution_id),
                    experiment_name=execution.experiment_name,
                    experiment_type=execution.experiment_type,
                    source_path=str(execution.source_path),
                    configuration_json=execution.configuration_json,
                    started_at=execution.started_at,
                    status="running",
                    finished_at=None,
                    error=None,
                    report_paths_json="[]",
                )
            )

    @override
    def finish(self, execution: ExperimentExecution) -> None:
        """Allow only one terminal transition while preserving the original inputs."""
        if execution.status == "running" or execution.finished_at is None:
            raise ValueError("Completed execution requires a terminal status and finish time")
        with self._sessions.transaction() as session:
            row = session.get(ExperimentExecutionORM, self._key(execution.execution_id))
            if row is None:
                raise ValueError("Execution was not started")
            original = self._record(row)
            if original != replace(execution, status="running", finished_at=None, error=None, report_paths=()):
                raise ValueError("Execution is already finished or its original inputs changed")
            result = session.execute(
                update(ExperimentExecutionORM)
                .where(
                    ExperimentExecutionORM.execution_id == row.execution_id, ExperimentExecutionORM.status == "running"
                )
                .values(
                    status=execution.status,
                    finished_at=execution.finished_at,
                    error=execution.error,
                    report_paths_json=json.dumps([str(path) for path in execution.report_paths]),
                )
            )
            if cast(CursorResult[tuple[()]], result).rowcount != 1:
                raise ValueError("Execution is already finished")

    @override
    def read(self, execution_id: int) -> ExperimentExecution | None:
        """Return a detached snapshot after closing the read session."""
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                ExperimentExecutionORM.__tablename__
            ):
                return None
            row = session.get(ExperimentExecutionORM, self._key(execution_id))
            return self._record(row) if row is not None else None

    @override
    def latest(self, experiment_name: str, *, successful_only: bool = False) -> ExperimentExecution | None:
        """Select the latest start time without scanning or sorting UUIDs in memory."""
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                ExperimentExecutionORM.__tablename__
            ):
                return None
            statement = select(ExperimentExecutionORM).where(ExperimentExecutionORM.experiment_name == experiment_name)
            if successful_only:
                statement = statement.where(ExperimentExecutionORM.status == "succeeded")
            row = session.scalars(
                statement.order_by(
                    ExperimentExecutionORM.started_at.desc(), ExperimentExecutionORM.execution_id.desc()
                ).limit(1)
            ).one_or_none()
            return self._record(row) if row is not None else None

    @override
    def read_batch(
        self, experiment_name: str, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[ExperimentExecution]:
        """Read one bounded page, retaining records for other experiments."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("History page size must be positive")
        statement = select(ExperimentExecutionORM).where(ExperimentExecutionORM.experiment_name == experiment_name)
        if cursor is not None:
            try:
                data = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
                if data["experiment_name"] != experiment_name:
                    raise ValueError("History cursor belongs to another experiment")
                key = self._key(int(data["execution_id"]))
            except (ValueError, TypeError, KeyError, binascii.Error) as error:
                raise ValueError("Invalid or mismatched history cursor") from error
            statement = statement.where(ExperimentExecutionORM.execution_id > key)
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                ExperimentExecutionORM.__tablename__
            ):
                return DataBatch(())
            rows = session.scalars(statement.order_by(ExperimentExecutionORM.execution_id).limit(limit + 1)).all()
            next_cursor = None
            if len(rows) > limit:
                payload = {"experiment_name": experiment_name, "execution_id": rows[limit - 1].execution_id}
                next_cursor = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
            return DataBatch(tuple(self._record(row) for row in rows[:limit]), next_cursor)

    @override
    def record_pending(self, execution: ExperimentExecution, items: Sequence[tuple[int, str]]) -> None:
        """Insert new step identities in one transaction for each page."""
        if not items:
            return
        with self._sessions.transaction() as session:
            session.execute(
                insert(ExecutionStepORM),
                [
                    {
                        "execution_id": self._key(execution.execution_id),
                        "experiment_name": execution.experiment_name,
                        "position": position,
                        "step_id": step_id,
                        "status": StepStatus.PENDING.value,
                        "tasks_total": 0,
                        "tasks_failed": 0,
                    }
                    for position, step_id in items
                ],
            )

    @override
    def record_step(
        self, execution: ExperimentExecution, position: int, step_id: str, status: StepStatus, total: int, failed: int
    ) -> None:
        """Record one lifecycle transition when step history is supported."""
        with self._sessions.transaction() as session:
            session.merge(
                ExecutionStepORM(
                    execution_id=self._key(execution.execution_id),
                    experiment_name=execution.experiment_name,
                    position=position,
                    step_id=step_id,
                    status=status.value,
                    tasks_total=total,
                    tasks_failed=failed,
                )
            )
