"""SQLAlchemy access to the user registry, separate from experiment databases."""

import os
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import cast
from uuid import UUID, uuid5

import psutil
from sqlalchemy import Table, delete, select, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing_extensions import override

from pysatl_experiment.persistence.abstract_experiment_lock import AbstractExperimentLock
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy.models.experiment_registration_orm import ExperimentRegistrationORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_lock import SQLAlchemyExperimentLock
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.utils.storage_connection import public_connection


class SQLAlchemyExperimentRegistryDAO(AbstractExperimentRegistryDAO):
    """Serialize ownership changes and retain failed deletions for retry."""

    def __init__(self, path: Path, *, lock: AbstractExperimentLock | None = None) -> None:
        self._path = path.expanduser().resolve()
        self._lock = (
            lock if lock is not None else SQLAlchemyExperimentLock(self._path.parent / f".{self._path.name}.locks")
        )
        self._deletion_locks: dict[UUID, AbstractContextManager[UUID | None]] = {}

    @contextmanager
    def _connection(self, *, read_only: bool = False) -> Iterator[Session]:
        with self._lock.acquire("registry-metadata", timeout=30):
            url = URL.create("sqlite", database=str(self._path))
            if read_only:
                url = URL.create("sqlite", database=f"{self._path.as_uri()}", query={"mode": "ro", "uri": "true"})
            sessions = SQLAlchemySessionManager(url)
            try:
                with sessions.session() as session, session.begin():
                    yield session
            finally:
                sessions.close()

    @staticmethod
    def _record(row: ExperimentRegistrationORM) -> ExperimentRegistration:
        return ExperimentRegistration(
            row.name,
            row.kind,
            Path(row.config_path),
            public_connection(row.storage_connection),
            UUID(row.registration_id),
        )

    @override
    def register(self, registration: ExperimentRegistration) -> ExperimentRegistration:
        """Reserve a name, rejecting a different kind, configuration, or database."""
        with self._lock.acquire(f"experiment:{registration.experiment_name}"):
            return self._register(registration)

    def _register(self, registration: ExperimentRegistration) -> ExperimentRegistration:
        registration = replace(registration, storage_connection=public_connection(registration.storage_connection))
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as session:
            cast(Table, ExperimentRegistrationORM.__table__).create(session.connection(), checkfirst=True)
            row = session.get(ExperimentRegistrationORM, registration.experiment_name)
            if row is not None:
                existing = self._record(row)
                if existing != replace(registration, registration_id=existing.registration_id):
                    raise ValueError("Experiment name is already bound to another kind, configuration, or database")
                if row.state == "deleting":
                    raise ValueError("Experiment deletion is in progress; retry delete before registering another run")
                row.storage_connection = existing.storage_connection
                return existing
            session.add(
                ExperimentRegistrationORM(
                    name=registration.experiment_name,
                    kind=registration.experiment_type,
                    config_path=str(registration.config_path),
                    storage_connection=registration.storage_connection,
                    registration_id=str(registration.registration_id),
                    state="registered",
                )
            )
            try:
                session.flush()
            except IntegrityError as error:
                raise ValueError("Configuration file is already registered to another experiment") from error
            return registration

    @override
    def read(self, name: str) -> ExperimentRegistration | None:
        """Read without creating an absent registry or initializing a schema."""
        if not self._path.is_file():
            return None
        with self._connection(read_only=True) as session:
            row = session.get(ExperimentRegistrationORM, name)
            return self._record(row) if row is not None else None

    @override
    def read_batch(self, *, cursor: str | None = None, limit: int = 100) -> DataBatch[ExperimentRegistration]:
        """Read registrations in stable name order using bounded pages."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("Registry page size must be positive")
        if not self._path.is_file():
            return DataBatch(())
        with self._connection(read_only=True) as session:
            rows = session.scalars(
                select(ExperimentRegistrationORM)
                .where(ExperimentRegistrationORM.name > (cursor or ""))
                .order_by(ExperimentRegistrationORM.name)
                .limit(limit + 1)
            ).all()
            records = tuple(self._record(row) for row in rows[:limit])
            return DataBatch(records, records[-1].experiment_name if len(rows) > limit else None)

    @staticmethod
    def _scope(registration: ExperimentRegistration, lock_id: UUID) -> UUID:
        """Require both the same registration and the same physical lock domain."""
        return uuid5(registration.registration_id, str(lock_id))

    @override
    @contextmanager
    def execution(self, registration: ExperimentRegistration) -> Iterator[UUID | None]:
        """Hold an exclusive lease across execution, recovering after process death."""
        with self._lock.acquire(f"experiment:{registration.experiment_name}") as lock_id:
            registration = self._register(registration)
            pid = os.getpid()
            started = psutil.Process(pid).create_time()
            with self._connection() as session:
                row = session.get(ExperimentRegistrationORM, registration.experiment_name)
                if row is None or self._record(row) != registration or row.state == "deleting":
                    raise ValueError("Experiment registration changed before execution")
                row.state, row.owner_pid, row.owner_started = "running", pid, started
            try:
                yield self._scope(registration, lock_id) if lock_id is not None else None
            finally:
                with self._connection() as session:
                    session.execute(
                        update(ExperimentRegistrationORM)
                        .where(
                            ExperimentRegistrationORM.name == registration.experiment_name,
                            ExperimentRegistrationORM.state == "running",
                            ExperimentRegistrationORM.owner_pid == pid,
                            ExperimentRegistrationORM.owner_started == started,
                        )
                        .values(state="registered", owner_pid=None, owner_started=None)
                    )

    @override
    @contextmanager
    def recovery(self, name: str) -> Iterator[tuple[ExperimentRegistration, UUID]]:
        """Check ownership under the run/delete lock without registering a new run."""
        with self._lock.acquire(f"experiment:{name}") as lock_id:
            if lock_id is None:
                raise ValueError("The lock has no persistent recovery identity")
            if not self._path.is_file():
                raise ValueError(f"Unknown experiment: {name!r}")
            with self._connection(read_only=True) as session:
                row = session.get(ExperimentRegistrationORM, name)
                if row is None:
                    raise ValueError(f"Unknown experiment: {name!r}")
                if row.state == "deleting":
                    raise ValueError("Experiment deletion is in progress")
                registration = self._record(row)
            yield registration, self._scope(registration, lock_id)

    @override
    def begin_deletion(self, registration: ExperimentRegistration) -> None:
        """Reserve an unchanged registration, permitting retries after failed cleanup."""
        lease = self._lock.acquire(f"experiment:{registration.experiment_name}")
        lease.__enter__()
        try:
            with self._connection() as session:
                row = session.get(ExperimentRegistrationORM, registration.experiment_name)
                if row is None or self._record(row) != registration:
                    raise ValueError("Experiment registration changed since confirmation")
                row.state = "deleting"
                row.owner_pid, row.owner_started = os.getpid(), psutil.Process().create_time()
        except BaseException:
            lease.__exit__(None, None, None)
            raise
        self._deletion_locks[registration.registration_id] = lease

    @override
    def release_deletion(self, registration: ExperimentRegistration) -> None:
        """Release the cleanup lease while retaining the retryable deleting state."""
        lease = self._deletion_locks.pop(registration.registration_id, None)
        if lease is None:
            return
        try:
            with self._connection() as session:
                session.execute(
                    update(ExperimentRegistrationORM)
                    .where(
                        ExperimentRegistrationORM.name == registration.experiment_name,
                        ExperimentRegistrationORM.registration_id == str(registration.registration_id),
                        ExperimentRegistrationORM.state == "deleting",
                        ExperimentRegistrationORM.owner_pid == os.getpid(),
                        ExperimentRegistrationORM.owner_started == psutil.Process().create_time(),
                    )
                    .values(owner_pid=None, owner_started=None)
                )
        finally:
            lease.__exit__(None, None, None)

    @override
    def remove(self, registration: ExperimentRegistration) -> None:
        """Remove the exact registration after its owned data and file are gone."""
        with self._connection() as session:
            row = session.get(ExperimentRegistrationORM, registration.experiment_name)
            if (
                row is None
                or self._record(row) != registration
                or row.state != "deleting"
                or registration.registration_id not in self._deletion_locks
            ):
                raise ValueError("Experiment registration changed during deletion")
            session.execute(
                delete(ExperimentRegistrationORM).where(ExperimentRegistrationORM.name == registration.experiment_name)
            )
        self.release_deletion(registration)
