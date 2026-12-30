"""Transactional sample storage with bounded keyset pagination."""

from collections.abc import Sequence
from dataclasses import asdict
from typing import Literal, cast

from sqlalchemy import ColumnElement, and_, delete, func, inspect, or_, select
from sqlalchemy.engine import CursorResult, RowMapping
from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.generated_sample import GeneratedSample
from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_delete_scope import GeneratedSampleDeleteScope
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.sample_binary_codec import SampleBinaryCodec
from pysatl_experiment.persistence.sqlalchemy.sample_cursor_codec import SampleCursorCodec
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
        if query.labelled_only:
            conditions.append(model.distribution_type.is_not(None))
        if query.series_id is not None:
            conditions.append(model.series_id == query.series_id)
        if query.sample_size is not None:
            conditions.append(model.sample_size == query.sample_size)
        if query.sample_index_start is not None:
            conditions.append(model.sample_index >= query.sample_index_start)
        if query.sample_index_stop is not None:
            conditions.append(model.sample_index < query.sample_index_stop)
        return conditions

    def _page(
        self,
        query: GeneratedSampleQuery,
        cursor: str | None,
        limit: int,
        operation: Literal["keys", "samples", "labelled_samples"],
    ) -> DataBatch[RowMapping]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        model = GeneratedSampleORM
        columns = (model.experiment_name, model.series_id, model.sample_size, model.sample_index)
        conditions = self._filters(query)
        if operation == "labelled_samples" and not query.labelled_only:
            conditions.append(model.distribution_type.is_not(None))
        if cursor is not None:
            key = SampleCursorCodec.decode(query, operation, cursor)
            values = (key.experiment_name, key.series_id, key.sample_size, key.sample_index)
            conditions.append(
                or_(*(and_(*(columns[j] == values[j] for j in range(i)), columns[i] > values[i]) for i in range(4)))
            )
        statement = select(*columns)
        if operation != "keys":
            statement = statement.add_columns(model.sample_payload)
        if operation == "labelled_samples":
            statement = statement.add_columns(model.distribution_type, model.parameters, model.sample_seed)
        with self._sessions.session() as session:
            if self._missing_tables_empty and not inspect(session.connection()).has_table(
                GeneratedSampleORM.__tablename__
            ):
                return DataBatch(())
            statement = statement.where(*conditions).order_by(*columns).limit(limit + 1)
            rows = session.execute(statement).mappings().all()
        next_cursor = None
        if len(rows) > limit:
            next_cursor = SampleCursorCodec.encode(query, operation, self._key(rows[limit - 1]))
        return DataBatch(tuple(rows[:limit]), next_cursor)

    @staticmethod
    def _key(row: RowMapping) -> GeneratedSampleKey:
        return GeneratedSampleKey(row["experiment_name"], row["series_id"], row["sample_size"], row["sample_index"])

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
        page = self._page(query, cursor, limit, "keys")
        return DataBatch(tuple(map(self._key, page.items)), page.next_cursor)

    @override
    def read_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[GeneratedSample]:
        """Decode detached observations without fetching label columns."""
        page = self._page(query, cursor, limit, "samples")
        return DataBatch(
            tuple(
                GeneratedSample(self._key(row), self._codec.decode(row["sample_payload"], size=row["sample_size"]))
                for row in page.items
            ),
            page.next_cursor,
        )

    @override
    def read_labelled_batch(
        self, query: GeneratedSampleQuery, *, cursor: str | None = None, limit: int = 100
    ) -> DataBatch[LabelledSample]:
        """Decode only labelled observations in a bounded index interval."""
        if None in (query.series_id, query.sample_size, query.sample_index_start, query.sample_index_stop):
            raise ValueError("Expected a bounded series query")
        page = self._page(query, cursor, limit, "labelled_samples")
        return DataBatch(
            tuple(
                LabelledSample(
                    self._key(row),
                    self._codec.decode(row["sample_payload"], size=row["sample_size"]),
                    row["distribution_type"],
                    tuple(sorted(row["parameters"].items())),
                    row["sample_seed"],
                )
                for row in page.items
            ),
            page.next_cursor,
        )

    def _encode(self, record: GeneratedSample) -> GeneratedSampleORM:
        row = GeneratedSampleORM(**asdict(record.key), sample_payload=self._codec.encode(record.sample))
        if isinstance(record, LabelledSample):
            row.distribution_type = record.distribution_type
            row.parameters = dict(record.parameters)
            row.sample_seed = record.sample_seed
        return row

    @override
    def write_batch(self, samples: Sequence[GeneratedSample]) -> None:
        """Insert the batch together and resolve duplicate keys inside the same transaction."""
        if not samples:
            return
        with self._sessions.transaction() as session:
            try:
                with session.begin_nested():
                    session.add_all(self._encode(record) for record in samples)
                    session.flush()
                return
            except IntegrityError:
                # Retry individual keys only when the fast batch insert failed.
                pass
            for record in samples:
                row = self._encode(record)
                key = tuple(asdict(record.key).values())
                existing = session.get(GeneratedSampleORM, key)
                if existing is None:
                    try:
                        with session.begin_nested():
                            session.add(row)
                            session.flush()
                        continue
                    except IntegrityError:
                        existing = session.get(GeneratedSampleORM, key)
                        if existing is None:
                            raise
                stored = self._codec.decode(existing.sample_payload, size=record.key.sample_size)
                if (
                    stored != record.sample
                    or existing.distribution_type != row.distribution_type
                    or existing.parameters != row.parameters
                    or existing.sample_seed != row.sample_seed
                ):
                    raise ValueError(f"Conflicting generated sample: {record.key}")

    @override
    def delete(self, scope: GeneratedSampleDeleteScope) -> int:
        """Delete the explicit selection in one transaction and return its size."""
        with self._sessions.transaction() as session:
            result = session.execute(delete(GeneratedSampleORM).where(*self._filters(scope.query)))
            return cast(CursorResult[tuple[()]], result).rowcount
