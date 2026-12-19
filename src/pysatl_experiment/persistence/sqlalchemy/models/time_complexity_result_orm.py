"""Relational representation of a raw timing block."""

from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class TimeComplexityResultORM(ORMBase):
    """Keep results independently of sample payload retention, without cascading deletion."""

    __tablename__ = "time_complexity_result"
    __table_args__ = (
        CheckConstraint("sample_size > 0", name="timing_positive_sample_size"),
        CheckConstraint("sample_index >= 0", name="timing_nonnegative_sample_index"),
        CheckConstraint("process_run >= 0", name="timing_nonnegative_process_run"),
        CheckConstraint("repeat_index >= 0", name="timing_nonnegative_repeat_index"),
        CheckConstraint("elapsed_ns >= 0", name="timing_nonnegative_elapsed_ns"),
        CheckConstraint("calls_count > 0", name="timing_positive_calls_count"),
    )

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    series_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    sample_size: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sample_index: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    criterion_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    measurement_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    process_run: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    repeat_index: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    elapsed_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    calls_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
