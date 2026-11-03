"""Transactional timing storage with bounded keyset pagination."""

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

from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.persistence.models.time_complexity_result_key import TimeComplexityResultKey
from pysatl_experiment.persistence.queries.time_complexity_result_delete_scope import TimeComplexityResultDeleteScope
from pysatl_experiment.persistence.queries.time_complexity_result_query import TimeComplexityResultQuery
from pysatl_experiment.persistence.sqlalchemy.models.time_complexity_result_orm import TimeComplexityResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyTimeComplexityResultDAO(AbstractTimeComplexityResultDAO):
    """Use independent sessions and atomic writes without exposing ORM objects.

    Concurrent inserts use a savepoint and the primary key for arbitration.
    Database lock, deadlock, and serialization errors propagate to the caller;
    this DAO never silently retries a transaction.
    """

    def __init__(self, sessions: SQLAlchemySessionManager, *, missing_tables_empty: bool = False) -> None:
        self._sessions = sessions
        self._missing_tables_empty = missing_tables_empty

    @staticmethod
    def _key_values(key: TimeComplexityResultKey) -> tuple[str, str, int, int, str, str, int, int]:
        sample = key.sample_key
        return (
            sample.experiment_name,
            sample.series_id,
            sample.sample_size,
            sample.sample_index,
            key.criterion_id,
            key.measurement_id,
            key.process_run,
            key.repeat_index,
        )

    @staticmethod
    def _filters(query: TimeComplexityResultQuery) -> list[ColumnElement[bool]]:
        model = TimeComplexityResultORM
        samples = query.samples
        conditions = [model.experiment_name == samples.experiment_name]
        if samples.series_id is not None:
            conditions.append(model.series_id == samples.series_id)
        if samples.sample_size is not None:
            conditions.append(model.sample_size == samples.sample_size)
        if samples.sample_index_start is not None:
            conditions.append(model.sample_index >= samples.sample_index_start)
        if samples.sample_index_stop is not None:
            conditions.append(model.sample_index < samples.sample_index_stop)
        for column, value in (
            (model.criterion_id, query.criterion_id),
            (model.measurement_id, query.measurement_id),
            (model.process_run, query.process_run),
            (model.repeat_index, query.repeat_index),
        ):
            if value is not None:
                conditions.append(column == value)
        return conditions

    @staticmethod
    def _cursor(query: TimeComplexityResultQuery, operation: str, key: TimeComplexityResultKey) -> str:
        data = {"version": 1, "query": asdict(query), "operation": operation, "key": asdict(key)}
        return base64.urlsafe_b64encode(json.dumps(data, sort_keys=True).encode()).decode()

    @staticmethod
    def _resume(query: TimeComplexityResultQuery, operation: str, cursor: str) -> TimeComplexityResultKey:
        try:
            data = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if data["version"] != 1 or data["query"] != asdict(query) or data["operation"] != operation:
                raise ValueError("Cursor belongs to another query or read operation")
            key_data = data["key"]
            key = TimeComplexityResultKey(
                sample_key=GeneratedSampleKey(**key_data["sample_key"]),
                criterion_id=key_data["criterion_id"],
                measurement_id=key_data["measurement_id"],
                process_run=key_data["process_run"],
                repeat_index=key_data["repeat_index"],
            )
            samples = query.samples
            sample = key.sample_key
            if (
                sample.experiment_name != samples.experiment_name
                or (samples.series_id is not None and sample.series_id != samples.series_id)
                or (samples.sample_size is not None and sample.sample_size != samples.sample_size)
                or (samples.sample_index_start is not None and sample.sample_index < samples.sample_index_start)
                or (samples.sample_index_stop is not None and sample.sample_index >= samples.sample_index_stop)
            ):
                raise ValueError("Cursor key is outside the query")
            for name in ("criterion_id", "measurement_id", "process_run", "repeat_index"):
                value = getattr(query, name)
                if value is not None and getattr(key, name) != value:
                    raise ValueError("Cursor key is outside the query")
            return key
        except (ValueError, TypeError, KeyError, AttributeError, binascii.Error) as error:
            raise ValueError("Invalid or mismatched timing cursor") from error

    def _page(
        self, query: TimeComplexityResultQuery, cursor: str | None, limit: int, *, keys_only: bool
    ) -> tuple[tuple[TimeComplexityResultKey, ...], tuple[tuple[int, int], ...], str | None]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        model = TimeComplexityResultORM
        columns = (
            model.experiment_name,
            model.series_id,
            model.sample_size,
            model.sample_index,
            model.criterion_id,
            model.measurement_id,
            model.process_run,
            model.repeat_index,
        )
        operation = "keys" if keys_only else "timings"
        conditions = self._filters(query)
        if cursor is not None:
            key = self._resume(query, operation, cursor)
            values = self._key_values(key)
            conditions.append(
                or_(*(and_(*(columns[j] == values[j] for j in range(i)), columns[i] > values[i]) for i in range(8)))
            )
        statement = select(*columns) if keys_only else select(*columns, model.elapsed_ns, model.calls_count)
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                TimeComplexityResultORM.__tablename__
            ):
                return (), (), None
            rows = session.execute(statement.where(*conditions).order_by(*columns).limit(limit + 1)).all()
            keys = tuple(
                TimeComplexityResultKey(
                    GeneratedSampleKey(row[0], row[1], row[2], row[3]), row[4], row[5], row[6], row[7]
                )
                for row in rows[:limit]
            )
            payloads = () if keys_only else tuple((row[8], row[9]) for row in rows[:limit])
        next_cursor = self._cursor(query, operation, keys[-1]) if len(rows) > limit else None
        return keys, payloads, next_cursor

    @override
    def count(self, query: TimeComplexityResultQuery) -> int:
        """Count measured blocks without loading observations."""
        with self._sessions.session() as session:
            return session.execute(
                select(func.count()).select_from(TimeComplexityResultORM).where(*self._filters(query))
            ).scalar_one()

    @override
    def read_keys_batch(
        self, query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResultKey]:
        """Read only key columns in deterministic composite-key order."""
        keys, _, next_cursor = self._page(query, cursor, limit, keys_only=True)
        return DataBatch(keys, next_cursor)

    @override
    def read_batch(
        self, query: TimeComplexityResultQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[TimeComplexityResult]:
        """Return detached block durations and call counts after closing the session."""
        keys, payloads, next_cursor = self._page(query, cursor, limit, keys_only=False)
        return DataBatch(
            tuple(
                TimeComplexityResult(key, payload[0], payload[1]) for key, payload in zip(keys, payloads, strict=True)
            ),
            next_cursor,
        )

    @override
    def write_batch(self, results: Sequence[TimeComplexityResult]) -> None:
        """Insert a caller-bounded batch atomically, rejecting conflicting values."""
        if not results:
            return
        with self._sessions.transaction() as session:
            for record in results:
                values = self._key_values(record.key)
                key = dict(
                    zip(
                        (
                            "experiment_name",
                            "series_id",
                            "sample_size",
                            "sample_index",
                            "criterion_id",
                            "measurement_id",
                            "process_run",
                            "repeat_index",
                        ),
                        values,
                        strict=True,
                    )
                )
                existing = session.get(TimeComplexityResultORM, values)
                if existing is None:
                    try:
                        with session.begin_nested():
                            session.add(
                                TimeComplexityResultORM(
                                    **key, elapsed_ns=record.elapsed_ns, calls_count=record.calls_count
                                )
                            )
                            session.flush()
                        continue
                    except IntegrityError:
                        existing = session.get(TimeComplexityResultORM, values)
                        if existing is None:
                            raise
                if (existing.elapsed_ns, existing.calls_count) != (record.elapsed_ns, record.calls_count):
                    raise ValueError(f"Conflicting timing result: {record.key}")

    @override
    def delete(self, scope: TimeComplexityResultDeleteScope) -> int:
        """Delete the explicit selection in one transaction and return its size."""
        with self._sessions.transaction() as session:
            result = session.execute(delete(TimeComplexityResultORM).where(*self._filters(scope.query)))
            return cast(CursorResult[tuple[()]], result).rowcount
