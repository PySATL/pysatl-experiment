"""Supply all operations and scoped components for power experiments."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from sqlalchemy import Table
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.factory.criterion.pysatl_cached_decision_method_factory import PysatlCachedDecisionMethodFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory
from pysatl_experiment.factory.provider.experiment_components_factory import ExperimentComponentsFactory
from pysatl_experiment.factory.provider.sql_alchemy_experiment_provider import SQLAlchemyExperimentProvider
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.models.power_calibration_orm import PowerCalibrationORM
from pysatl_experiment.persistence.sqlalchemy.models.power_execution_result_orm import PowerExecutionResultORM
from pysatl_experiment.persistence.sqlalchemy.models.power_result_orm import PowerResultORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_generated_sample_dao import SQLAlchemyGeneratedSampleDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_power_execution_result_dao import (
    SQLAlchemyPowerExecutionResultDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_power_result_dao import SQLAlchemyPowerResultDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.configuration.power_config_parser import PowerConfigParser
from pysatl_experiment.service.criterion.pysatl_calibration_identity_resolver import PysatlCalibrationIdentityResolver
from pysatl_experiment.service.criterion.pysatl_calibration_resolver import PysatlCalibrationResolver
from pysatl_experiment.service.generation.generation_step import GenerationStep
from pysatl_experiment.service.planning.power_experiment_planner import PowerExperimentPlanner
from pysatl_experiment.service.power.power_calculation_service import PowerCalculationService
from pysatl_experiment.service.power.power_calibration_service import PowerCalibrationService
from pysatl_experiment.service.power.power_deletion_step import PowerDeletionStep
from pysatl_experiment.service.power.power_experiment_step import PowerExperimentStep
from pysatl_experiment.service.power.power_report_step import PowerReportStep
from pysatl_experiment.service.power.power_result_binding_step import PowerResultBindingStep
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.service.reporting.xhtml2_pdf_converter import Xhtml2PDFConverter
from pysatl_experiment.types.configuration.power_experiment_config import PowerExperimentConfig


if TYPE_CHECKING:
    from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase

    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class PowerExperimentProvider(SQLAlchemyExperimentProvider[PowerExperimentConfig]):
    """Register power configuration, planning, execution, and cleanup together."""

    @property
    @override
    def kind(self) -> str:
        """Return the experiment kind."""
        return "power"

    @override
    def create_config_parser(self) -> AbstractConfigParser[PowerExperimentConfig]:
        """Return structural validation without library discovery."""
        return PowerConfigParser()

    @override
    def storage_connection(self, config: PowerExperimentConfig) -> str:
        """Return this kind's configured storage connection."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Return owned tables in foreign-key-safe deletion order."""
        return (
            cast(Table, PowerExecutionResultORM.__table__),
            cast(Table, PowerResultORM.__table__),
            cast(Table, PowerCalibrationORM.__table__),
            cast(Table, GeneratedSampleORM.__table__),
        )

    @override
    def assemble(
        self, config: PowerExperimentConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[PowerExperimentConfig]:
        """Build checkpoint planning without opening the shared catalog."""
        return self._assemble(config, sessions, None, inspection=inspection)

    @override
    @contextmanager
    def open_components(
        self, config: PowerExperimentConfig, sessions: SQLAlchemySessionManager
    ) -> Iterator[AbstractExperimentFactory[PowerExperimentConfig]]:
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
        config: PowerExperimentConfig,
        sessions: SQLAlchemySessionManager,
        catalog: "AlchemyDatabase | None",
        *,
        inspection: bool = False,
    ) -> AbstractExperimentFactory[PowerExperimentConfig]:
        samples = SQLAlchemyGeneratedSampleDAO(sessions, missing_tables_empty=inspection)
        results = SQLAlchemyPowerResultDAO(sessions)
        generators, criteria = PysatlSampleGeneratorFactory(), PysatlCriterionFactory()
        calibrations = PysatlCalibrationIdentityResolver(criteria)
        planner = PowerExperimentPlanner(samples, generators, criteria, calibrations, atomic=sessions.atomic)

        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            if catalog is None:
                raise RuntimeError("Execution components require an open criterion catalog")
            calibration_resolver = PysatlCalibrationResolver(
                criteria,
                PysatlCachedDecisionMethodFactory(catalog),
                catalog,
                seed=config.generate.seed,
                create_generator=generators.create_native,
            )
            runners, converter = BatchRunnerFactory(), Xhtml2PDFConverter()
            return {
                "delete": PowerDeletionStep(samples, results),
                "generate": GenerationStep(
                    generators,
                    DbBatchItemWriter(samples.write_batch),
                    runners,
                    progress=self._progress,
                    durable_writes=config.run_mode != "overwrite",
                ),
                "calculate_power": PowerExperimentStep(
                    PowerCalibrationService(results, calibration_resolver, progress=self._progress),
                    PowerCalculationService(samples, criteria, results, runners, progress=self._progress),
                ),
                "bind_power_results": PowerResultBindingStep(
                    PowerResultReader(results), SQLAlchemyPowerExecutionResultDAO(sessions), execution_id
                ),
                "report": PowerReportStep(results, converter, execution_id=execution_id, progress=self._progress),
            }

        return ExperimentComponentsFactory(self.create_config_parser(), planner, steps)

    @override
    def create_configuration_flow(self) -> "AbstractConfigurationFlow":
        """Supply the interactive dialog for this experiment kind."""
        from pysatl_experiment.cli.interactive.flows.power_configuration_flow import PowerConfigurationFlow

        return PowerConfigurationFlow()
