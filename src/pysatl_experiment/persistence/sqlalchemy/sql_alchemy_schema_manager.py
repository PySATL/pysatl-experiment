"""Explicit schema initialization without configuration-loading side effects."""

from typing import cast

from sqlalchemy import Table

from pysatl_experiment.persistence.sqlalchemy.models.critical_value_reference_orm import CriticalValueReferenceORM
from pysatl_experiment.persistence.sqlalchemy.models.efficiency_result_orm import EfficiencyResultORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_identity_orm import ExperimentIdentityORM
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.models.power_calibration_orm import PowerCalibrationORM
from pysatl_experiment.persistence.sqlalchemy.models.power_result_orm import PowerResultORM
from pysatl_experiment.persistence.sqlalchemy.models.time_complexity_result_orm import TimeComplexityResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager


class SQLAlchemySchemaManager:
    """Create missing initial tables; existing schemas require separate migrations."""

    def __init__(self, sessions: SQLAlchemySessionManager) -> None:
        self._sessions = sessions

    def create_schema(self) -> None:
        """Create the currently implemented schema without deleting existing data."""
        GeneratedSampleORM.metadata.create_all(
            self._sessions.engine,
            tables=[
                cast(Table, ExecutionScopeORM.__table__),
                cast(Table, ExecutionStepORM.__table__),
                cast(Table, ExperimentExecutionORM.__table__),
                cast(Table, ExperimentIdentityORM.__table__),
                cast(Table, GeneratedSampleORM.__table__),
                cast(Table, TimeComplexityResultORM.__table__),
                cast(Table, PowerCalibrationORM.__table__),
                cast(Table, PowerResultORM.__table__),
                cast(Table, EfficiencyResultORM.__table__),
                cast(Table, CriticalValueReferenceORM.__table__),
            ],
        )
