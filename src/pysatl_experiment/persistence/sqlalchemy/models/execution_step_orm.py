"""Lifecycle and processor counters for one position in an execution plan."""

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class ExecutionStepORM(ORMBase):
    """Keep repeated step identifiers distinct within the same run."""

    __tablename__ = "experiment_execution_step"

    execution_id: Mapped[str] = mapped_column(String(39), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    experiment_name: Mapped[str] = mapped_column(String(255), index=True)
    step_id: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    tasks_total: Mapped[int] = mapped_column(BigInteger)
    tasks_failed: Mapped[int] = mapped_column(BigInteger)
