"""Supply all operations and scoped components for critical_value experiments."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from sqlalchemy import Table
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory
from pysatl_experiment.factory.provider.experiment_components_factory import ExperimentComponentsFactory
from pysatl_experiment.factory.provider.sql_alchemy_experiment_provider import SQLAlchemyExperimentProvider
from pysatl_experiment.persistence.sqlalchemy.models.critical_value_reference_orm import CriticalValueReferenceORM
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_critical_value_reference_dao import (
    SQLAlchemyCriticalValueReferenceDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_generated_sample_dao import SQLAlchemyGeneratedSampleDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.configuration.critical_value_config_parser import CriticalValueConfigParser
from pysatl_experiment.service.criterion.pysatl_calibration_identity_resolver import PysatlCalibrationIdentityResolver
from pysatl_experiment.service.criterion.pysatl_critical_value_service import PysatlCriticalValueService
from pysatl_experiment.service.critical_value.critical_value_calculation_service import CriticalValueCalculationService
from pysatl_experiment.service.critical_value.critical_value_deletion_step import CriticalValueDeletionStep
from pysatl_experiment.service.critical_value.critical_value_experiment_step import CriticalValueExperimentStep
from pysatl_experiment.service.critical_value.critical_value_report_step import CriticalValueReportStep
from pysatl_experiment.service.generation.generation_step import GenerationStep
from pysatl_experiment.service.planning.critical_value_experiment_planner import CriticalValueExperimentPlanner
from pysatl_experiment.service.reporting.xhtml2_pdf_converter import Xhtml2PDFConverter
from pysatl_experiment.types.configuration.critical_value_experiment_config import CriticalValueExperimentConfig


if TYPE_CHECKING:
    from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase

    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class CriticalValueExperimentProvider(SQLAlchemyExperimentProvider[CriticalValueExperimentConfig]):
    """Register critical_value configuration, planning, execution, and cleanup together."""

    @property
    @override
    def kind(self) -> str:
        """Return the experiment kind."""
        return "critical_value"

    @override
    def create_config_parser(self) -> AbstractConfigParser[CriticalValueExperimentConfig]:
        """Return structural validation without library discovery."""
        return CriticalValueConfigParser()

    @override
    def storage_connection(self, config: CriticalValueExperimentConfig) -> str:
        """Return this kind's configured storage connection."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Return owned tables in foreign-key-safe deletion order."""
        return (
            cast(Table, CriticalValueReferenceORM.__table__),
            cast(Table, GeneratedSampleORM.__table__),
        )

    @override
    def assemble(
        self, config: CriticalValueExperimentConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[CriticalValueExperimentConfig]:
        """Build checkpoint planning without opening the shared catalog."""
        return self._assemble(config, sessions, None, inspection=inspection)

    @override
    @contextmanager
    def open_components(
        self, config: CriticalValueExperimentConfig, sessions: SQLAlchemySessionManager
    ) -> Iterator[AbstractExperimentFactory[CriticalValueExperimentConfig]]:
        """Own the native catalog only during execution."""
        from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase

        catalog = AlchemyDatabase(config.storage_connection)
        try:
            catalog.init()
            yield self._assemble(config, sessions, catalog)
        finally:
            catalog.dispose()

    def _assemble(
        self,
        config: CriticalValueExperimentConfig,
        sessions: SQLAlchemySessionManager,
        catalog: "AlchemyDatabase | None",
        *,
        inspection: bool = False,
    ) -> AbstractExperimentFactory[CriticalValueExperimentConfig]:
        samples = SQLAlchemyGeneratedSampleDAO(sessions, missing_tables_empty=inspection)
        results = SQLAlchemyCriticalValueReferenceDAO(sessions)
        generators, criteria = PysatlSampleGeneratorFactory(), PysatlCriterionFactory()
        calibrations = PysatlCalibrationIdentityResolver(criteria)
        planner = CriticalValueExperimentPlanner(samples, generators, criteria, calibrations, atomic=sessions.atomic)

        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            if catalog is None:
                raise RuntimeError("Execution components require an open criterion catalog")
            runners, converter = BatchRunnerFactory(), Xhtml2PDFConverter()
            calculations = PysatlCriticalValueService(catalog, criteria, samples, runners, progress=self._progress)
            return {
                "delete": CriticalValueDeletionStep(samples, results),
                "generate": GenerationStep(
                    generators,
                    DbBatchItemWriter(samples.write_batch),
                    runners,
                    progress=self._progress,
                    durable_writes=config.run_mode != "overwrite",
                ),
                "calculate_critical_values": CriticalValueExperimentStep(
                    CriticalValueCalculationService(calculations, results, progress=self._progress),
                ),
                "report": CriticalValueReportStep(
                    results, calculations, converter, execution_id=execution_id, progress=self._progress
                ),
            }

        return ExperimentComponentsFactory(self.create_config_parser(), planner, steps)

    @override
    def create_configuration_flow(self) -> "AbstractConfigurationFlow":
        """Supply the interactive dialog for this experiment kind."""
        from pysatl_experiment.cli.interactive.flows.critical_value_configuration_flow import (
            CriticalValueConfigurationFlow,
        )

        return CriticalValueConfigurationFlow()
