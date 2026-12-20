"""Store labelled samples separately from criterion inputs."""

from collections.abc import Sequence

from sqlalchemy import delete, inspect, select
from typing_extensions import override

from pysatl_experiment.persistence.abstract_labelled_sample_dao import AbstractLabelledSampleDAO
from pysatl_experiment.persistence.models.data_batch import DataBatch
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy.models.labelled_sample_orm import LabelledSampleORM
from pysatl_experiment.persistence.sqlalchemy.sample_binary_codec import SampleBinaryCodec
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyLabelledSampleDAO(AbstractLabelledSampleDAO):
    """Use short transactions and index-only checkpoint reads."""

    def __init__(self, sessions: SQLAlchemySessionManager, *, missing_tables_empty: bool = False) -> None:
        self._sessions = sessions
        self._inspection = missing_tables_empty
        self._codec = SampleBinaryCodec()

    @override
    def read_indices(self, query: GeneratedSampleQuery, cursor: str | None, limit: int) -> DataBatch[int]:
        """Read one ordered page within a bounded generation interval."""
        if (
            query.series_id is None
            or query.sample_size is None
            or query.sample_index_start is None
            or query.sample_index_stop is None
            or limit < 1
        ):
            raise ValueError("Expected a bounded series query and positive page size")
        model = LabelledSampleORM
        statement = select(model.sample_index).where(
            model.experiment_name == query.experiment_name,
            model.series_id == query.series_id,
            model.sample_size == query.sample_size,
            model.sample_index >= query.sample_index_start,
            model.sample_index < query.sample_index_stop,
        )
        if cursor is not None:
            statement = statement.where(model.sample_index > int(cursor))
        with self._sessions.session() as session:
            if self._inspection and not inspect(session.connection()).has_table(model.__tablename__):
                return DataBatch(())
            rows = session.scalars(statement.order_by(model.sample_index).limit(limit + 1)).all()
            return DataBatch(tuple(rows[:limit]), str(rows[limit - 1]) if len(rows) > limit else None)

    @override
    def write_batch(self, items: Sequence[LabelledSample]) -> None:
        """Save labels, seeds and encoded observations in the same row."""
        with self._sessions.transaction() as session:
            for item in items:
                key = item.key
                session.add(
                    LabelledSampleORM(
                        experiment_name=key.experiment_name,
                        series_id=key.series_id,
                        sample_size=key.sample_size,
                        sample_index=key.sample_index,
                        distribution_type=item.distribution_type,
                        parameters=dict(item.parameters),
                        sample_seed=item.sample_seed,
                        sample_payload=self._codec.encode(item.sample),
                    )
                )

    @override
    def delete(self, experiment_name: str) -> None:
        """Delete only the requested experiment's samples."""
        with self._sessions.transaction() as session:
            session.execute(delete(LabelledSampleORM).where(LabelledSampleORM.experiment_name == experiment_name))
