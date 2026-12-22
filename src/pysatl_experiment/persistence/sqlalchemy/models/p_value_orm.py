"""Compact Monte Carlo checkpoints owned by the efficiency experiment."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class PValueORM(ORMBase):
    """Key a complete observation by the resolved inputs and algorithm version."""

    __tablename__ = "efficiency_p_value"

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    point_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    point_json: Mapped[str] = mapped_column(Text)
