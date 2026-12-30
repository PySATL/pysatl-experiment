"""Transactional persistence of power execution references."""

from collections.abc import Iterable, Iterator
from decimal import Decimal

from pydantic import TypeAdapter
from sqlalchemy import inspect, select
from typing_extensions import override

from pysatl_experiment.persistence.abstract_power_execution_result_dao import AbstractPowerExecutionResultDAO
from pysatl_experiment.persistence.models.power_execution_result import PowerExecutionResult
from pysatl_experiment.persistence.sqlalchemy.models.power_execution_result_orm import PowerExecutionResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.types.power.power_series import PowerSeries


class SQLAlchemyPowerExecutionResultDAO(AbstractPowerExecutionResultDAO):
    """Stream resolved metadata while leaving binomial counts in power_result."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions
        self._series = TypeAdapter(PowerSeries)

    @override
    def write(self, bindings: Iterable[PowerExecutionResult], *, batch_size: int) -> None:
        """Flush bounded batches in a single transaction."""
        if batch_size <= 0:
            raise ValueError("Binding batch size must be positive")
        with self._sessions.transaction() as session:
            for position, binding in enumerate(bindings, 1):
                series = binding.series
                session.add(
                    PowerExecutionResultORM(
                        experiment_name=series.samples.experiment_name,
                        execution_id=f"{binding.execution_id:039d}",
                        scenario_name=series.scenario_name,
                        significance_level=str(binding.significance_level.normalize()),
                        criterion_id=series.criterion_spec.criterion_id,
                        sample_size=series.calibration.sample_size,
                        position=position,
                        series_json=self._series.dump_json(series).decode(),
                        calibration_id=binding.calibration_id,
                        result_id=binding.result_id,
                    )
                )
                if position % batch_size == 0:
                    session.flush()

    @override
    def iterate(
        self, experiment_name: str, execution_id: int, scenario_name: str, alpha: Decimal
    ) -> Iterator[PowerExecutionResult]:
        """Treat databases predating execution references as unbound sources."""
        model = PowerExecutionResultORM
        statement = (
            select(model)
            .where(
                model.experiment_name == experiment_name,
                model.execution_id == f"{execution_id:039d}",
                model.scenario_name == scenario_name,
                model.significance_level == str(alpha.normalize()),
            )
            .order_by(model.position)
            .execution_options(yield_per=100)
        )
        with self._sessions.session() as session:
            if not inspect(session.connection()).has_table(model.__tablename__):
                return
            for row in session.scalars(statement):
                series = self._series.validate_json(row.series_json)
                if (
                    series.samples.experiment_name != experiment_name
                    or series.scenario_name != scenario_name
                    or series.criterion_spec.criterion_id != row.criterion_id
                    or series.calibration.sample_size != row.sample_size
                    or series.samples.sample_size != row.sample_size
                ):
                    raise ValueError("Inconsistent power execution binding")
                yield PowerExecutionResult(execution_id, series, alpha, row.calibration_id, row.result_id)
