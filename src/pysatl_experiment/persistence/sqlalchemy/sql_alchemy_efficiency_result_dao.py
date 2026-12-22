"""SQLAlchemy persistence for efficiency checkpoints."""

import json
from collections.abc import Mapping
from dataclasses import asdict

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.persistence.sqlalchemy.models.efficiency_result_orm import EfficiencyResultORM
from pysatl_experiment.persistence.sqlalchemy.models.p_value_orm import PValueORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.efficiency.p_value_point import PValuePoint
from pysatl_experiment.types.efficiency.power_point import PowerPoint


class SQLAlchemyEfficiencyResultDAO(AbstractEfficiencyResultDAO):
    """Store self-contained estimates with idempotent writes."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    @override
    def read(self, experiment_name: str, result_id: str) -> EfficiencyEstimate | BahadurEstimate | None:
        """Return the exact saved estimate, if present."""
        with self._sessions.session() as session:
            row = session.get(EfficiencyResultORM, (experiment_name, result_id))
            if row is None:
                return None
            estimate = json.loads(row.estimate_json)
            if "model" in estimate:
                interval = estimate["confidence_interval"]
                return BahadurEstimate(
                    estimate["rho"],
                    estimate["standard_error"],
                    (interval[0], interval[1]) if interval is not None else None,
                    estimate["model"],
                    tuple(PValuePoint(**point) for point in estimate["points"]),
                )
            lower, upper = estimate["confidence_interval"]
            return EfficiencyEstimate(
                estimate["rho"],
                estimate["standard_error"],
                (lower, upper),
                tuple(PowerPoint(**point) for point in estimate["points"]),
                estimate.get("analytic"),
            )

    @override
    def write_batch(
        self,
        experiment_name: str,
        source_execution_id: int,
        estimates: Mapping[str, EfficiencyEstimate | BahadurEstimate],
    ) -> None:
        """Write one transaction and reject conflicting duplicates."""
        with self._sessions.transaction() as session:
            for result_id, estimate in estimates.items():
                key = (experiment_name, result_id)
                payload = json.dumps(asdict(estimate), sort_keys=True, allow_nan=False)
                row = session.get(EfficiencyResultORM, key)
                if row is None:
                    try:
                        with session.begin_nested():
                            session.add(
                                EfficiencyResultORM(
                                    experiment_name=experiment_name,
                                    result_id=result_id,
                                    source_execution_id=str(source_execution_id),
                                    estimate_json=payload,
                                )
                            )
                            session.flush()
                        continue
                    except IntegrityError:
                        row = session.get(EfficiencyResultORM, key, populate_existing=True)
                if row is None or row.source_execution_id != str(source_execution_id) or row.estimate_json != payload:
                    raise ValueError("Conflicting efficiency estimate")

    @override
    def delete(self, experiment_name: str) -> None:
        """Remove only the selected experiment's efficiency rows."""
        with self._sessions.transaction() as session:
            session.execute(delete(EfficiencyResultORM).where(EfficiencyResultORM.experiment_name == experiment_name))
            session.execute(delete(PValueORM).where(PValueORM.experiment_name == experiment_name))
