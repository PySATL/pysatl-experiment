"""Transactional sample storage with bounded keyset pagination."""

import base64
import binascii
import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import cast

from sqlalchemy import ColumnElement, and_, delete, func, inspect, or_, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.sample_binary_codec import SampleBinaryCodec
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyGeneratedSampleDAO(AbstractGeneratedSampleDAO):
    """Use independent sessions and atomic writes without exposing ORM objects.

    Concurrent inserts use a savepoint and the primary key for arbitration.
    Database lock, deadlock, and serialization errors propagate to the caller;
    this DAO never silently retries a transaction.
    """

    def __init__(self, sessions: SQLAlchemySessionManager, *, missing_tables_empty: bool = False) -> None:
        self._sessions = sessions
        self._missing_tables_empty = missing_tables_empty
        self._codec = SampleBinaryCodec()

    @staticmethod
    def _filters(query: GeneratedSampleQuery) -> list[ColumnElement[bool]]:
        model = GeneratedSampleORM
        conditions = [model.experiment_name == query.experiment_name]
        if query.series_id is not None:
            conditions.append(model.series_id == query.series_id)
        if query.sample_size is not None:
            conditions.append(model.sample_size == query.sample_size)
        if query.sample_index_start is not None:
            conditions.append(model.sample_index >= query.sample_index_start)
        if query.sample_index_stop is not None:
            conditions.append(model.sample_index < query.sample_index_stop)
        return conditions

    @staticmethod
    def _cursor(query: GeneratedSampleQuery, operation: str, key: GeneratedSampleKey) -> str:
        data = {"version": 1, "query": asdict(query), "operation": operation, "key": asdict(key)}
        return base64.urlsafe_b64encode(json.dumps(data, sort_keys=True).encode()).decode()

    @staticmethod
    def _resume(query: GeneratedSampleQuery, operation: str, cursor: str) -> GeneratedSampleKey:
        try:
            data = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if data["version"] != 1 or data["query"] != asdict(query) or data["operation"] != operation:
                raise ValueError("Cursor belongs to another query or read operation")
            key = GeneratedSampleKey(**data["key"])
            if (
                key.experiment_name != query.experiment_name
                or (query.series_id is not None and key.series_id != query.series_id)
                or (query.sample_size is not None and key.sample_size != query.sample_size)
                or (query.sample_index_start is not None and key.sample_index < query.sample_index_start)
                or (query.sample_index_stop is not None and key.sample_index >= query.sample_index_stop)
            ):
                raise ValueError("Cursor key is outside the query")
            return key
        except (ValueError, TypeError, KeyError, AttributeError, binascii.Error) as error:
            raise ValueError("Invalid or mismatched sample cursor") from error

    def _page(
        self, query: GeneratedSampleQuery, cursor: str | None, limit: int, *, keys_only: bool
    ) -> tuple[tuple[GeneratedSampleKey, ...], tuple[bytes, ...], str | None]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        model = GeneratedSampleORM
        columns = (model.experiment_name, model.series_id, model.sample_size, model.sample_index)
        operation = "keys" if keys_only else "samples"
        conditions = self._filters(query)
        if cursor is not None:
            key = self._resume(query, operation, cursor)
            values = (key.experiment_name, key.series_id, key.sample_size, key.sample_index)
            conditions.append(
                or_(*(and_(*(columns[j] == values[j] for j in range(i)), columns[i] > values[i]) for i in range(4)))
            )
        statement = select(*columns) if keys_only else select(*columns, model.sample_payload)
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                GeneratedSampleORM.__tablename__
            ):
                return (), (), None
            rows = session.execute(statement.where(*conditions).order_by(*columns).limit(limit + 1)).all()
            keys = tuple(GeneratedSampleKey(row[0], row[1], row[2], row[3]) for row in rows[:limit])
            payloads = () if keys_only else tuple(row[4] for row in rows[:limit])
        next_cursor = self._cursor(query, operation, keys[-1]) if len(rows) > limit else None
        return keys, payloads, next_cursor

    @override
    def count(self, query: GeneratedSampleQuery) -> int:
        """Count matching records without selecting binary values."""
        with self._sessions.session() as session:
            return session.execute(
                select(func.count()).select_from(GeneratedSampleORM).where(*self._filters(query))
            ).scalar_one()

    @override
    def read_keys_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSampleKey]:
        """Read only key columns in deterministic composite-key order."""
        keys, _, next_cursor = self._page(query, cursor, limit, keys_only=True)
        return DataBatch(keys, next_cursor)

    @override
    def read_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSample]:
        """Decode detached, immutable observations after closing the read session."""
        keys, payloads, next_cursor = self._page(query, cursor, limit, keys_only=False)
        return DataBatch(
            tuple(
                GeneratedSample(key, self._codec.decode(payload, size=key.sample_size))
                for key, payload in zip(keys, payloads, strict=True)
            ),
            next_cursor,
        )

    @override
    def write_batch(self, samples: Sequence[GeneratedSample]) -> None:
        """Insert a caller-bounded batch atomically, rejecting conflicting values."""
        if not samples:
            return
        with self._sessions.transaction() as session:
            for record in samples:
                key = asdict(record.key)
                existing = session.get(GeneratedSampleORM, tuple(key.values()))
                if existing is None:
                    try:
                        with session.begin_nested():
                            session.add(GeneratedSampleORM(**key, sample_payload=self._codec.encode(record.sample)))
                            session.flush()
                        continue
                    except IntegrityError:
                        existing = session.get(GeneratedSampleORM, tuple(key.values()))
                        if existing is None:
                            raise
                stored = self._codec.decode(existing.sample_payload, size=record.key.sample_size)
                if stored != record.sample:
                    raise ValueError(f"Conflicting generated sample: {record.key}")

    @override
    def delete(self, scope: GeneratedSampleDeleteScope) -> int:
        """Delete the explicit selection in one transaction and return its size."""
        with self._sessions.transaction() as session:
            result = session.execute(delete(GeneratedSampleORM).where(*self._filters(scope.query)))
            return cast(CursorResult[tuple[()]], result).rowcount
