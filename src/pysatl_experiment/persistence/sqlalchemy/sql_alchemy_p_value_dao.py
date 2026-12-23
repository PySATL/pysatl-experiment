"""SQLAlchemy storage for Bahadur inputs."""

import json
from dataclasses import asdict

from typing_extensions import override

from pysatl_experiment.persistence.abstract_p_value_dao import AbstractPValueDAO
from pysatl_experiment.persistence.sqlalchemy.models.p_value_orm import PValueORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint


class SQLAlchemyPValueDAO(AbstractPValueDAO):
    """Commit each observation before starting work on the next size."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    @override
    def read(self, experiment_name: str, point_id: str) -> PValuePoint | None:
        """Return the raw count, threshold and sampling metadata."""
        with self._sessions.session() as session:
            row = session.get(PValueORM, (experiment_name, point_id))
            return PValuePoint(**json.loads(row.point_json)) if row is not None else None

    @override
    def write(self, experiment_name: str, point_id: str, point: PValuePoint) -> None:
        """Allow repeated identical writes under the experiment execution lock."""
        payload = json.dumps(asdict(point), sort_keys=True, allow_nan=False)
        with self._sessions.transaction() as session:
            row = session.get(PValueORM, (experiment_name, point_id))
            if row is None:
                session.add(PValueORM(experiment_name=experiment_name, point_id=point_id, point_json=payload))
            elif row.point_json != payload:
                raise ValueError("Conflicting p-value checkpoint")
