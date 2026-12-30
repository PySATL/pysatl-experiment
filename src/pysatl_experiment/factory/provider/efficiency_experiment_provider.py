"""Compose efficiency estimation with the shared SQLAlchemy lifecycle."""

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, cast

from sqlalchemy import Table
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory
from pysatl_experiment.factory.provider.experiment_components_factory import ExperimentComponentsFactory
from pysatl_experiment.factory.provider.sql_alchemy_experiment_provider import SQLAlchemyExperimentProvider
from pysatl_experiment.persistence.sqlalchemy.models.efficiency_result_orm import EfficiencyResultORM
from pysatl_experiment.persistence.sqlalchemy.models.p_value_orm import PValueORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_efficiency_result_dao import SQLAlchemyEfficiencyResultDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_execution_dao import (
    SQLAlchemyExperimentExecutionDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_p_value_dao import SQLAlchemyPValueDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_power_execution_result_dao import (
    SQLAlchemyPowerExecutionResultDAO,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_power_result_dao import SQLAlchemyPowerResultDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_efficiency_estimator import AbstractEfficiencyEstimator
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.batch.batch_runner import BatchRunner
from pysatl_experiment.service.configuration.efficiency_config_parser import EfficiencyConfigParser
from pysatl_experiment.service.criterion.pysatl_calibration_identity_resolver import PysatlCalibrationIdentityResolver
from pysatl_experiment.service.efficiency.bahadur_calculation_step import BahadurCalculationStep
from pysatl_experiment.service.efficiency.bahadur_estimator import BahadurEstimator
from pysatl_experiment.service.efficiency.efficiency_calculation_step import EfficiencyCalculationStep
from pysatl_experiment.service.efficiency.efficiency_deletion_step import EfficiencyDeletionStep
from pysatl_experiment.service.efficiency.efficiency_report_step import EfficiencyReportStep
from pysatl_experiment.service.efficiency.hodges_lehmann_estimator import HodgesLehmannEstimator
from pysatl_experiment.service.efficiency.normal_location_scale_exponent import NormalLocationScaleExponent
from pysatl_experiment.service.efficiency.p_value_calculation_step import PValueCalculationStep
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.service.planning.bahadur_experiment_planner import BahadurExperimentPlanner
from pysatl_experiment.service.planning.efficiency_experiment_planner import EfficiencyExperimentPlanner
from pysatl_experiment.service.power.power_result_reader import PowerResultReader
from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.service.reporting.xhtml2_pdf_converter import Xhtml2PDFConverter
from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class EfficiencyExperimentProvider(SQLAlchemyExperimentProvider[EfficiencyExperimentConfig]):
    """Register configuration, execution, and cleanup for efficiency measurements."""

    @property
    @override
    def kind(self) -> str:
        """Return the registered kind."""
        return "efficiency"

    def strategies(self) -> Mapping[tuple[str, str], Callable[[], AbstractEfficiencyEstimator]]:
        """Supply estimators that consume saved power curves."""
        return {("hl", "numeric"): HodgesLehmannEstimator}

    @override
    def create_config_parser(self) -> EfficiencyConfigParser:
        """Validate against the supplied strategies."""
        return EfficiencyConfigParser((*self.strategies(), ("bahadur", "numeric")))

    @override
    def storage_connection(self, config: EfficiencyExperimentConfig) -> str:
        """Return the database containing the source and efficiency results."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Own estimates and Monte Carlo checkpoints."""
        return (cast(Table, EfficiencyResultORM.__table__), cast(Table, PValueORM.__table__))

    @override
    def assemble(
        self, config: EfficiencyExperimentConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[EfficiencyExperimentConfig]:
        """Build a planner and lazily supply the execution steps."""
        source = PowerCurveReader(
            SQLAlchemyExperimentExecutionDAO(sessions, missing_tables_empty=inspection),
            PowerResultReader(SQLAlchemyPowerResultDAO(sessions)),
            SQLAlchemyPowerExecutionResultDAO(sessions),
        )
        criteria = PysatlCriterionFactory()
        generators = PysatlSampleGeneratorFactory()
        calibrations = PysatlCalibrationIdentityResolver(criteria)
        planner = EfficiencyExperimentPlanner(source, BahadurExperimentPlanner(generators, criteria, calibrations))

        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            results = SQLAlchemyEfficiencyResultDAO(sessions)
            points = SQLAlchemyPValueDAO(sessions)
            strategies = {key: create() for key, create in self.strategies().items()}
            return {
                "delete": EfficiencyDeletionStep(results),
                "calculate_efficiency": EfficiencyCalculationStep(
                    source, results, strategies, (NormalLocationScaleExponent(),)
                ),
                "calculate_p_value": PValueCalculationStep(generators, criteria, points, BatchRunner()),
                "calculate_bahadur": BahadurCalculationStep(points, results, BahadurEstimator(), execution_id),
                "report": EfficiencyReportStep(
                    results, Xhtml2PDFConverter(), execution_id, label_resolver=CriterionLabelResolver()
                ),
            }

        return ExperimentComponentsFactory(self.create_config_parser(), planner, steps)

    @override
    def create_configuration_flow(self) -> "AbstractConfigurationFlow":
        """Supply an interactive dialog for source and report settings."""
        from pysatl_experiment.cli.interactive.flows.efficiency_configuration_flow import EfficiencyConfigurationFlow

        return EfficiencyConfigurationFlow()
