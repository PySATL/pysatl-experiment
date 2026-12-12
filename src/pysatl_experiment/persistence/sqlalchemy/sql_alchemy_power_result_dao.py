"""Atomic, conflict-detecting power progress persistence."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_power_result_dao import AbstractPowerResultDAO
from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.persistence.models.power_result import PowerResult
from pysatl_experiment.persistence.sqlalchemy.models.power_calibration_orm import PowerCalibrationORM
from pysatl_experiment.persistence.sqlalchemy.models.power_result_orm import PowerResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity


class SQLAlchemyPowerResultDAO(AbstractPowerResultDAO):
    """Use short-lived sessions and reject conflicting retries without partial writes."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    @staticmethod
    def _calibration(row: PowerCalibrationORM) -> PowerCalibration:
        data = json.loads(row.identity_json)
        data["parameters"] = tuple(tuple(pair) for pair in data["parameters"])
        return PowerCalibration(
            CalibrationIdentity(**data), Decimal(row.significance_level), row.source_count, row.lower, row.upper
        )

    @override
    def read_calibration(self, experiment_name: str, calibration_id: str) -> PowerCalibration | None:
        """Read immutable bounds without consulting the shared catalog."""
        with self._sessions.session() as session:
            row = session.get(PowerCalibrationORM, (experiment_name, calibration_id))
            return self._calibration(row) if row is not None else None

    @override
    def write_calibrations(self, experiment_name: str, items: Sequence[PowerCalibration]) -> None:
        """Commit identical retries or roll back the entire batch on conflict."""
        with self._sessions.transaction() as session:
            for item in items:
                key = (experiment_name, item.calibration_id)
                row = session.get(PowerCalibrationORM, key)
                if row is None:
                    try:
                        with session.begin_nested():
                            session.add(
                                PowerCalibrationORM(
                                    experiment_name=experiment_name,
                                    calibration_id=item.calibration_id,
                                    identity_json=json.dumps(asdict(item.identity), sort_keys=True),
                                    significance_level=str(item.significance_level),
                                    source_count=item.source_count,
                                    lower=item.lower,
                                    upper=item.upper,
                                )
                            )
                            session.flush()
                        continue
                    except IntegrityError:
                        row = session.get(PowerCalibrationORM, key, populate_existing=True)
                if row is None or self._calibration(row) != item:
                    raise ValueError("Conflicting frozen calibration; use overwrite to adopt another source")

    @override
    def read(self, experiment_name: str, result_id: str) -> PowerResult | None:
        """Read a complete aggregate for the exact work identity."""
        with self._sessions.session() as session:
            row = session.get(PowerResultORM, (experiment_name, result_id))
            return (
                PowerResult(row.experiment_name, row.result_id, row.samples_count, row.rejected_count) if row else None
            )

    @override
    def write_batch(self, items: Sequence[PowerResult]) -> None:
        """Save compact aggregates atomically with idempotent retry semantics."""
        with self._sessions.transaction() as session:
            for item in items:
                key = (item.experiment_name, item.result_id)
                row = session.get(PowerResultORM, key)
                if row is None:
                    try:
                        with session.begin_nested():
                            session.add(PowerResultORM(**asdict(item)))
                            session.flush()
                        continue
                    except IntegrityError:
                        row = session.get(PowerResultORM, key, populate_existing=True)
                if row is None or (row.samples_count, row.rejected_count) != (item.samples_count, item.rejected_count):
                    raise ValueError("Conflicting power aggregate")

    @override
    def delete(self, experiment_name: str) -> None:
        """Remove only experiment-owned power records in one transaction."""
        with self._sessions.transaction() as session:
            session.execute(delete(PowerResultORM).where(PowerResultORM.experiment_name == experiment_name))
            session.execute(delete(PowerCalibrationORM).where(PowerCalibrationORM.experiment_name == experiment_name))
