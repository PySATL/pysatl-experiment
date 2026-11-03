"""Experiment ownership links without duplicate critical bounds."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class CriticalValueReferenceORM(ORMBase):
    """Link work to library results without a cross-backend foreign key."""

    __tablename__ = "critical_value_reference"
    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    work_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    calculation_id: Mapped[str] = mapped_column(String(255))
