"""Execution-specific references to reusable power checkpoints."""

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class PowerExecutionResultORM(ORMBase):
    """Preserve the exact series used in a run, including backend revisions."""

    __tablename__ = "power_execution_result"

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    execution_id: Mapped[str] = mapped_column(String(39), primary_key=True)
    scenario_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    significance_level: Mapped[str] = mapped_column(String(32), primary_key=True)
    criterion_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    sample_size: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    position: Mapped[int] = mapped_column(BigInteger)
    series_json: Mapped[str] = mapped_column(Text)
    calibration_id: Mapped[str] = mapped_column(String(64))
    result_id: Mapped[str] = mapped_column(String(64))
