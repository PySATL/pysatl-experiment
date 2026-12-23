"""Optional recovery ownership for registered attempts."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class ExecutionScopeORM(ORMBase):
    """Bind an attempt to its original registration and lock without altering legacy rows."""

    __tablename__ = "experiment_execution_scope"

    execution_id: Mapped[str] = mapped_column(String(39), primary_key=True)
    experiment_name: Mapped[str] = mapped_column(String(255), index=True)
    scope_id: Mapped[str] = mapped_column(String(36))
