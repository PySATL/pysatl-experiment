"""SQLAlchemy representation of permanent execution history."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class ExperimentExecutionORM(ORMBase):
    """Store UUID integers as decimal text to avoid backend integer overflow."""

    __tablename__ = "experiment_execution"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="execution_valid_status"),
        Index("ix_execution_experiment", "experiment_name", "execution_id"),
    )

    execution_id: Mapped[str] = mapped_column(String(39), primary_key=True)
    experiment_name: Mapped[str] = mapped_column(String(255))
    experiment_type: Mapped[str] = mapped_column(String(255))
    source_path: Mapped[str] = mapped_column(Text)
    configuration_json: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_paths_json: Mapped[str] = mapped_column(Text)
