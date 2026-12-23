"""Explicit registration of the experiment kinds shipped with the application."""

from typing import cast

from sqlalchemy import Table

from pysatl_experiment.factory.provider.critical_value_experiment_provider import CriticalValueExperimentProvider
from pysatl_experiment.factory.provider.efficiency_experiment_provider import EfficiencyExperimentProvider
from pysatl_experiment.factory.provider.experiment_provider_registry import ExperimentProviderRegistry
from pysatl_experiment.factory.provider.generation_only_experiment_provider import GenerationOnlyExperimentProvider
from pysatl_experiment.factory.provider.power_experiment_provider import PowerExperimentProvider
from pysatl_experiment.factory.provider.time_complexity_experiment_provider import TimeComplexityExperimentProvider
from pysatl_experiment.persistence.sqlalchemy.models.execution_scope_orm import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.models.execution_step_orm import ExecutionStepORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_execution_orm import ExperimentExecutionORM
from pysatl_experiment.persistence.sqlalchemy.models.experiment_identity_orm import ExperimentIdentityORM
from pysatl_experiment.persistence.sqlalchemy.models.generated_sample_orm import GeneratedSampleORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_experiment_deletion_dao import SQLAlchemyExperimentDeletionDAO


def default_experiment_providers() -> ExperimentProviderRegistry:
    """Register built-ins with atomic cleanup across all their owned tables.

    A name globally identifies one experiment. Permanent deletion also removes
    stray records under that name from other built-in tables, as before.
    Table ownership is obtained from providers rather than a second table list.
    """
    provider_types = (
        TimeComplexityExperimentProvider,
        CriticalValueExperimentProvider,
        PowerExperimentProvider,
        EfficiencyExperimentProvider,
        GenerationOnlyExperimentProvider,
    )
    tables = tuple(dict.fromkeys(table for provider in provider_types for table in provider().owned_tables()))
    identity = cast(Table, ExperimentIdentityORM.__table__)
    samples = cast(Table, GeneratedSampleORM.__table__)
    cleanup = SQLAlchemyExperimentDeletionDAO(
        (
            cast(Table, ExecutionScopeORM.__table__),
            cast(Table, ExecutionStepORM.__table__),
            cast(Table, ExperimentExecutionORM.__table__),
            *(table for table in tables if table is not samples),
            samples,
            identity,
        ),
        identity_table=identity,
    )
    return ExperimentProviderRegistry(provider(deletion_handler=cleanup) for provider in provider_types)
