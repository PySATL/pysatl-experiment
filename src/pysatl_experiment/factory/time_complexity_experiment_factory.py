"""Supply components for time complexity experiments."""

from collections.abc import Mapping
from contextlib import nullcontext

from typing_extensions import override

from pysatl_experiment.factory.abstract_batch_runner_factory import AbstractBatchRunnerFactory
from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory
from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.abstract_time_complexity_result_dao import AbstractTimeComplexityResultDAO
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_measurement_session import AbstractMeasurementSession
from pysatl_experiment.service.abstract_time_complexity_identity_service import AbstractTimeComplexityIdentityService
from pysatl_experiment.service.abstract_time_complexity_report_renderer import AbstractTimeComplexityReportRenderer
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.configuration.time_complexity_config_parser import TimeComplexityConfigParser
from pysatl_experiment.service.deletion.time_complexity_deletion_step import TimeComplexityDeletionStep
from pysatl_experiment.service.generation.generation_step import GenerationStep
from pysatl_experiment.service.measurement.perf_counter_statistic_timer import PerfCounterStatisticTimer
from pysatl_experiment.service.measurement.process_measurement_session import ProcessMeasurementSession
from pysatl_experiment.service.measurement.time_complexity_measurement_step import TimeComplexityMeasurementStep
from pysatl_experiment.service.planning.time_complexity_experiment_planner import TimeComplexityExperimentPlanner
from pysatl_experiment.service.progress.abstract_progress_observer import AbstractProgressObserver
from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.service.reporting.jinja_time_complexity_report_renderer import JinjaTimeComplexityReportRenderer
from pysatl_experiment.service.reporting.time_complexity_report_step import TimeComplexityReportStep
from pysatl_experiment.service.reporting.xhtml2_pdf_converter import Xhtml2PDFConverter
from pysatl_experiment.types.configuration.time_complexity_experiment_config import TimeComplexityExperimentConfig
from pysatl_experiment.types.planning.experiment_plan import AtomicScope
from pysatl_experiment.types.planning.time_complexity_step_ids import TimeComplexityStepIds


class TimeComplexityExperimentFactory(AbstractExperimentFactory[TimeComplexityExperimentConfig]):
    """Supply parsers and assemble planning from explicitly bound dependencies.

    Callers supply DAO instances bound to the configured storage and compatible
    generator, criterion, and identity services. Runtime factories own resources.
    Configuration-only callers need no persistence dependencies.
    """

    def __init__(
        self,
        *,
        sample_dao: AbstractGeneratedSampleDAO | None = None,
        result_dao: AbstractTimeComplexityResultDAO | None = None,
        identity_service: AbstractTimeComplexityIdentityService | None = None,
        generator_factory: AbstractSampleGeneratorFactory | None = None,
        criterion_factory: AbstractCriterionFactory | None = None,
        batch_runner_factory: AbstractBatchRunnerFactory | None = None,
        report_renderer: AbstractTimeComplexityReportRenderer | None = None,
        measurement_session: AbstractMeasurementSession | None = None,
        step_ids: TimeComplexityStepIds | None = None,
        progress: AbstractProgressObserver | None = None,
        atomic: AtomicScope = nullcontext,
    ) -> None:
        self._atomic = atomic
        self._progress = progress
        self._report_renderer = report_renderer
        self._measurement_session = measurement_session
        self._generators = generator_factory
        self._criteria = criterion_factory
        self._runners = batch_runner_factory
        self._sample_dao = sample_dao
        self._result_dao = result_dao
        self._identity_service = identity_service
        self._step_ids = step_ids

    @override
    def create_config_parser(self) -> AbstractConfigParser[TimeComplexityExperimentConfig]:
        """Return a parser for the time complexity configuration model."""
        return TimeComplexityConfigParser()

    @override
    def create_planner(
        self, config: TimeComplexityExperimentConfig
    ) -> AbstractExperimentPlanner[TimeComplexityExperimentConfig]:
        """Create a planner using supplied DAOs without opening a database."""
        if (
            self._sample_dao is None
            or self._result_dao is None
            or self._identity_service is None
            or self._generators is None
            or self._criteria is None
        ):
            raise NotImplementedError(
                "Time complexity planner assembly requires sample_dao, result_dao, "
                "identity_service, generator_factory, and criterion_factory; "
                "use a runtime factory or bind these dependencies explicitly."
            )
        return TimeComplexityExperimentPlanner(
            self._sample_dao,
            self._result_dao,
            self._identity_service,
            generator_factory=self._generators,
            criterion_factory=self._criteria,
            step_ids=self._step_ids,
            atomic=self._atomic,
        )

    @override
    def create_steps(
        self, config: TimeComplexityExperimentConfig, *, execution_id: int | None = None
    ) -> Mapping[str, AbstractExperimentStep]:
        """Supply generation and all remaining steps when their dependencies are bound."""
        if self._sample_dao is None or self._generators is None:
            raise NotImplementedError("Time complexity step assembly requires sample_dao and generator_factory.")
        ids = self._step_ids if self._step_ids is not None else TimeComplexityStepIds()
        steps: dict[str, AbstractExperimentStep] = {
            ids.generation: GenerationStep(
                self._generators,
                DbBatchItemWriter(self._sample_dao.write_batch),
                self._runners if self._runners is not None else BatchRunnerFactory(),
                progress=self._progress,
                durable_writes=config.run_mode != "overwrite",
            )
        }

        if self._result_dao is not None and self._criteria is not None:
            session = self._measurement_session
            if session is None:
                session = ProcessMeasurementSession(self._criteria, PerfCounterStatisticTimer())
            steps[ids.measurement] = TimeComplexityMeasurementStep(
                self._sample_dao, self._result_dao, session, progress=self._progress
            )
        if self._result_dao is not None:
            steps[ids.deletion] = TimeComplexityDeletionStep(self._sample_dao, self._result_dao)
            renderer = (
                self._report_renderer
                if self._report_renderer is not None
                else JinjaTimeComplexityReportRenderer(pdf_converter=Xhtml2PDFConverter(), progress=self._progress)
            )
            steps[ids.report] = TimeComplexityReportStep(
                self._result_dao,
                renderer,
                label_resolver=CriterionLabelResolver(),
                execution_id=execution_id,
                progress=self._progress,
            )
        return steps
