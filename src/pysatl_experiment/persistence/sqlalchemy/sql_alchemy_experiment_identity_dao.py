"""Claim immutable experiment kinds before any execution or overwrite."""

from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_experiment_identity_dao import AbstractExperimentIdentityDAO
from pysatl_experiment.persistence.sqlalchemy.models.experiment_identity_orm import ExperimentIdentityORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyExperimentIdentityDAO(AbstractExperimentIdentityDAO):
    """Protect names for direct runtime callers as well as CLI registrations."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    @override
    def claim(self, name: str, kind: str) -> None:
        """Accept the same kind or reject a change before any experiment data is deleted."""
        with self._sessions.transaction() as session:
            row = session.get(ExperimentIdentityORM, name)
            if row is None:
                try:
                    with session.begin_nested():
                        session.add(ExperimentIdentityORM(experiment_name=name, experiment_type=kind))
                        session.flush()
                    return
                except IntegrityError:
                    row = session.get(ExperimentIdentityORM, name, populate_existing=True)
            if row is None or row.experiment_type != kind:
                raise ValueError(f"Experiment {name!r} is already bound to another experiment type")
