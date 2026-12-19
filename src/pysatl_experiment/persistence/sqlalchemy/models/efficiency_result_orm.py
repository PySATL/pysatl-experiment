"""Persist the estimate and provenance for an exact efficiency result."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class EfficiencyResultORM(ORMBase):
    """Checkpoint one estimation with its observed power points."""

    __tablename__ = "efficiency_result"

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_execution_id: Mapped[str] = mapped_column(String(39))
    estimate_json: Mapped[str] = mapped_column(Text)
