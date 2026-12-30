"""Relational representation of one generated sample."""

from sqlalchemy import JSON, BigInteger, CheckConstraint, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class GeneratedSampleORM(ORMBase):
    """Store observations with an optional complete set of generation labels."""

    __tablename__ = "generated_sample"
    __table_args__ = (
        CheckConstraint("sample_size > 0", name="generated_sample_positive_size"),
        CheckConstraint("sample_index >= 0", name="generated_sample_nonnegative_index"),
        CheckConstraint(
            "(distribution_type IS NULL AND parameters IS NULL AND sample_seed IS NULL) OR "
            "(distribution_type IS NOT NULL AND parameters IS NOT NULL AND sample_seed IS NOT NULL)",
            name="generated_sample_complete_labels",
        ),
    )

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    series_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    sample_size: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sample_index: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sample_payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    distribution_type: Mapped[str | None] = mapped_column(String(255))
    parameters: Mapped[dict[str, float] | None] = mapped_column(JSON(none_as_null=True))
    sample_seed: Mapped[int | None] = mapped_column(BigInteger)
