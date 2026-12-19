"""Database-local protection of an experiment name's immutable kind."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase


class ExperimentIdentityORM(ORMBase):
    """Keep kind ownership even when overwrite removes all experiment observations."""

    __tablename__ = "experiment_identity"

    experiment_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    experiment_type: Mapped[str] = mapped_column(String(255), nullable=False)
