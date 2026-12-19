"""User registry records independent of experiment result databases."""

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class ExperimentRegistrationORM(ORMBase):
    """Retain name ownership and lifecycle state until permanent cleanup completes."""

    __tablename__ = "experiments"

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(String(255))
    config_path: Mapped[str] = mapped_column(Text, unique=True)
    storage_connection: Mapped[str] = mapped_column("connection", Text)
    registration_id: Mapped[str] = mapped_column(String(36), unique=True)
    state: Mapped[str] = mapped_column(String(32))
    owner_pid: Mapped[int | None] = mapped_column(Integer)
    owner_started: Mapped[float | None] = mapped_column(Float)
