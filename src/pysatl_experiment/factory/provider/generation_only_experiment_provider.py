"""Compose labelled generation with the shared SQLAlchemy lifecycle."""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import cached_property
from typing import TYPE_CHECKING, cast

from sqlalchemy import Table
from typing_extensions import override

from pysatl_experiment.factory.abstract_experiment_factory import AbstractExperimentFactory
from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory
from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.factory.generation.pysatl_labelled_generator_factory import PysatlLabelledGeneratorFactory
from pysatl_experiment.factory.provider.experiment_components_factory import ExperimentComponentsFactory
from pysatl_experiment.factory.provider.sql_alchemy_experiment_provider import SQLAlchemyExperimentProvider
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_generated_sample_dao import SQLAlchemyGeneratedSampleDAO
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_inspection_session_factory import (
    SQLAlchemyInspectionSessionFactory,
)
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.service.abstract_labelled_series_resolver import AbstractLabelledSeriesResolver
from pysatl_experiment.service.batch.writer.db_batch_item_writer import DbBatchItemWriter
from pysatl_experiment.service.configuration.generation_only_config_parser import GenerationOnlyConfigParser
from pysatl_experiment.service.generation.generation_only_deletion_step import GenerationOnlyDeletionStep
from pysatl_experiment.service.generation.labelled_generation_step import LabelledGenerationStep
from pysatl_experiment.service.generation.labelled_sample_read_service import LabelledSampleReadService
from pysatl_experiment.service.generation.labelled_series_resolver import LabelledSeriesResolver
from pysatl_experiment.service.planning.generation_only_experiment_planner import GenerationOnlyExperimentPlanner
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig


if TYPE_CHECKING:
    from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow


class GenerationOnlyExperimentProvider(SQLAlchemyExperimentProvider[GenerationOnlyExperimentConfig]):
    """Register configuration, execution, and cleanup of standalone generation."""

    @property
    @override
    def kind(self) -> str:
        """Return the registered kind."""
        return "generation_only"

    @override
    def create_config_parser(self) -> GenerationOnlyConfigParser:
        """Supply structural validation."""
        return GenerationOnlyConfigParser()

    @override
    def storage_connection(self, config: GenerationOnlyExperimentConfig) -> str:
        """Return the database containing the labelled samples."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Use the shared generated sample table."""
        return (cast(Table, GeneratedSampleORM.__table__),)

    @cached_property
    def _generators(self) -> AbstractSampleGeneratorFactory:
        return PysatlLabelledGeneratorFactory()

    def create_series_resolver(self) -> AbstractLabelledSeriesResolver:
        """Use the same generator metadata for planning, generation and reading."""
        return LabelledSeriesResolver(self._generators)

    @contextmanager
    def open_samples(self, config: GenerationOnlyExperimentConfig) -> Iterator[LabelledSampleReadService]:
        """Open existing samples for inspection without creating tables or recording a run."""
        with SQLAlchemyInspectionSessionFactory().open(self.storage_connection(config)) as sessions:
            samples = SQLAlchemyGeneratedSampleDAO(sessions, missing_tables_empty=True)
            yield LabelledSampleReadService(samples, self.create_series_resolver())

    @override
    def assemble(
        self, config: GenerationOnlyExperimentConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[GenerationOnlyExperimentConfig]:
        """Build a planner and lazily supply the execution steps."""
        samples = SQLAlchemyGeneratedSampleDAO(sessions, missing_tables_empty=inspection)
        planner = GenerationOnlyExperimentPlanner(samples, self.create_series_resolver(), atomic=sessions.atomic)

        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            return {
                "delete": GenerationOnlyDeletionStep(samples),
                "generate": LabelledGenerationStep(
                    self._generators,
                    DbBatchItemWriter(samples.write_batch),
                    BatchRunnerFactory(),
                    progress=self._progress,
                    durable_writes=config.run_mode != "overwrite",
                ),
            }

        return ExperimentComponentsFactory(self.create_config_parser(), planner, steps)

    @override
    def create_configuration_flow(self) -> "AbstractConfigurationFlow":
        """Supply an interactive dialog for labelled generation."""
        from pysatl_experiment.cli.interactive.flows.generation_only_configuration_flow import (
            GenerationOnlyConfigurationFlow,
        )

        return GenerationOnlyConfigurationFlow()
