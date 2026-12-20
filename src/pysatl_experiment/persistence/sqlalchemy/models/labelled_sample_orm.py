"""Relational representation of one labelled sample."""

from sqlalchemy import JSON, BigInteger, CheckConstraint, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class LabelledSampleORM(ORMBase):
    """Store a logical composite key and versioned binary float64 observations."""

    __tablename__ = "labelled_sample"
    __table_args__ = (
        CheckConstraint("sample_size > 0", name="labelled_sample_positive_size"),
        CheckConstraint("sample_index >= 0", name="labelled_sample_nonnegative_index"),
    )

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    series_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    sample_size: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sample_index: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sample_payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    distribution_type: Mapped[str] = mapped_column(String(255))
    parameters: Mapped[dict[str, float]] = mapped_column(JSON)
    sample_seed: Mapped[int] = mapped_column(BigInteger)
