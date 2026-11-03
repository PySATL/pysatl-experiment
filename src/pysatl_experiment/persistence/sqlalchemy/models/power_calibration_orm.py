"""Experiment-owned immutable critical areas."""

from sqlalchemy import BigInteger, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class PowerCalibrationORM(ORMBase):
    """Persist exact alpha and native calibration metadata for restart stability."""

    __tablename__ = "power_calibration"
    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    calibration_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    identity_json: Mapped[str] = mapped_column(Text)
    significance_level: Mapped[str] = mapped_column(String(32))
    source_count: Mapped[int] = mapped_column(BigInteger)
    lower: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper: Mapped[float | None] = mapped_column(Float, nullable=True)
