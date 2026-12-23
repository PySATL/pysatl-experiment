"""Use a separate SQLite transaction to lock each experiment across containers."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool
from typing_extensions import override

from pysatl_experiment.persistence.abstract_experiment_lock import AbstractExperimentLock


class SQLAlchemyExperimentLock(AbstractExperimentLock):
    """Let the filesystem and SQLite release ownership when a process dies.

    Lock files must remain at stable paths: deleting one can split ownership
    between old and new inodes. The containing directory must be shared with
    the registry by all processes, including Docker containers.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._filesystem_checked = False

    @override
    @contextmanager
    def acquire(self, name: str, *, timeout: float = 0) -> Iterator[UUID]:
        """Hold a nonblocking exclusive transaction until the scope exits."""
        if timeout < 0:
            raise ValueError("Lock timeout must be nonnegative")
        self._check_filesystem()
        self._directory.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(name.encode()).hexdigest()
        engine = create_engine(
            URL.create("sqlite", database=str(self._directory / f"{key}.sqlite")),
            connect_args={"timeout": timeout},
            poolclass=NullPool,
        )
        try:
            with engine.connect() as connection:
                try:
                    connection.exec_driver_sql("BEGIN EXCLUSIVE")
                    # Persist a random identity in the lock file itself. Different mount
                    # paths can refer to the same file, or the same path to different files.
                    if not connection.exec_driver_sql(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lock_identity'"
                    ).scalar():
                        connection.exec_driver_sql("CREATE TABLE lock_identity (id TEXT PRIMARY KEY)")
                        connection.exec_driver_sql("INSERT INTO lock_identity VALUES (?)", (str(uuid4()),))
                        connection.commit()
                        # Ownership starts only after reacquiring the initialized file.
                        connection.exec_driver_sql("BEGIN EXCLUSIVE")
                    identity = UUID(connection.exec_driver_sql("SELECT id FROM lock_identity").scalar_one())
                except OperationalError as error:
                    original = error.orig
                    if getattr(original, "sqlite_errorcode", None) not in (5, 6) and str(original) not in (
                        "database is locked",
                        "database table is locked",
                    ):
                        raise
                    raise ValueError(
                        "Experiment is already running or experiment deletion is already running"
                    ) from error
                yield identity
        finally:
            engine.dispose()

    def _check_filesystem(self) -> None:
        if self._filesystem_checked:
            return
        mounts = Path("/proc/mounts")
        if mounts.is_file():
            target = self._directory.resolve()
            matched = ""
            filesystem = ""
            for line in mounts.read_text().splitlines():
                fields = line.split()
                mount = fields[1].replace("\\040", " ").replace("\\134", "\\")
                if target.is_relative_to(Path(mount)) and len(mount) > len(matched):
                    matched, filesystem = mount, fields[2]
            if filesystem == "fakeowner":
                raise ValueError(
                    "This shared filesystem does not provide cross-container locks; "
                    "set PYSATL_EXPERIMENT_LOCK_DIRECTORY to a shared native Docker volume"
                )
        self._filesystem_checked = True
