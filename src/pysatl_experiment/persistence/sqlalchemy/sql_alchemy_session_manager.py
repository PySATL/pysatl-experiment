"""Own synchronous SQLAlchemy connections and short-lived sessions."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker


class SQLAlchemySessionManager:
    """Create independent sessions; callers explicitly close the owning manager.

    Construction does not connect or create a schema. In-memory SQLite uses
    SQLAlchemy's default per-thread connection behavior; use a file database
    when accessing the same database from multiple threads.
    """

    def __init__(self, url: str | URL) -> None:
        self._engine = create_engine(url)
        self._sessions = sessionmaker(self._engine, expire_on_commit=False)
        self._closed = False
        self._group: ContextVar[Session | None] = ContextVar("write_group", default=None)

    @property
    def engine(self) -> Engine:
        """Expose the engine for schema administration within persistence."""
        if self._closed:
            raise RuntimeError("Session manager is closed")
        return self._engine

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Release a read session, rolling back its implicit transaction on exit."""
        if self._closed:
            raise RuntimeError("Session manager is closed")
        with self._sessions() as session:
            yield session

    @contextmanager
    def atomic(self) -> Iterator[None]:
        """Commit a group of sequential DAO writes together, flushing each batch."""
        if self._group.get() is not None:
            raise RuntimeError("Nested transaction groups are not supported")
        with self.transaction() as session:
            token = self._group.set(session)
            try:
                yield
            finally:
                self._group.reset(token)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Commit on success, roll back on failure, and always close the session."""
        if (group := self._group.get()) is not None:
            yield group
            group.flush()
            return
        with self.session() as session, session.begin():
            # sqlite3 legacy transaction mode does not begin before SAVEPOINT.
            if self._engine.dialect.name == "sqlite":
                session.connection().exec_driver_sql("BEGIN")
            yield session

    def close(self) -> None:
        """Dispose pooled connections; reject subsequent operations."""
        self._closed = True
        self._engine.dispose()
