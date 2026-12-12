"""Atomic persistence of experiment-owned library calculation references."""

from collections.abc import Sequence
from dataclasses import asdict

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_critical_value_reference_dao import AbstractCriticalValueReferenceDAO
from pysatl_experiment.persistence.models.critical_value_result_reference import CriticalValueResultReference
from pysatl_experiment.persistence.sqlalchemy.models.critical_value_reference_orm import CriticalValueReferenceORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemyCriticalValueReferenceDAO(AbstractCriticalValueReferenceDAO):
    """Use short-lived sessions and detect conflicting retries."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    @staticmethod
    def _result(row: CriticalValueReferenceORM) -> CriticalValueResultReference:
        return CriticalValueResultReference(row.experiment_name, row.work_id, row.calculation_id)

    @override
    def read(self, experiment_name: str, work_id: str) -> CriticalValueResultReference | None:
        """Read a saved ownership link without consulting the shared catalog."""
        with self._sessions.session() as session:
            row = session.get(CriticalValueReferenceORM, (experiment_name, work_id))
            return self._result(row) if row is not None else None

    @override
    def write_batch(self, items: Sequence[CriticalValueResultReference]) -> None:
        """Commit a reference batch or roll back conflicting result identifiers."""
        with self._sessions.transaction() as session:
            for item in items:
                key = (item.experiment_name, item.work_id)
                row = session.get(CriticalValueReferenceORM, key)
                if row is None:
                    try:
                        with session.begin_nested():
                            session.add(CriticalValueReferenceORM(**asdict(item)))
                            session.flush()
                        continue
                    except IntegrityError:
                        row = session.get(CriticalValueReferenceORM, key, populate_existing=True)
                if row is None or row.calculation_id != item.calculation_id:
                    raise ValueError("Conflicting critical-value reference; use overwrite")

    @override
    def delete(self, experiment_name: str) -> None:
        """Preserve shared calibrations and other experiments."""
        with self._sessions.transaction() as session:
            session.execute(
                delete(CriticalValueReferenceORM).where(CriticalValueReferenceORM.experiment_name == experiment_name)
            )
