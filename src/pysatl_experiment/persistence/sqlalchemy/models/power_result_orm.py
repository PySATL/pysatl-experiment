"""Compact power aggregate checkpoints."""

from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class PowerResultORM(ORMBase):
    """Store only binomial counts for exact source-range and calibration identities."""

    __tablename__ = "power_result"
    __table_args__ = (
        CheckConstraint("samples_count > 0", name="power_positive_count"),
        CheckConstraint("rejected_count >= 0 AND rejected_count <= samples_count", name="power_valid_rejections"),
    )
    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    samples_count: Mapped[int] = mapped_column(BigInteger)
    rejected_count: Mapped[int] = mapped_column(BigInteger)
