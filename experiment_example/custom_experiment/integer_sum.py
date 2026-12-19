"""Run an independently registered experiment that sums integers from 1 to N.

Run this file with the project's installed dependencies. The tutorial deliberately
keeps its classes together; production extensions should separate configuration,
planning, execution, and persistence into their corresponding packages.
"""

import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, ValidationError
from sqlalchemy import BigInteger, Column, MetaData, String, Table, insert, inspect, select
from typing_extensions import override

from pysatl_experiment.cli import create_cli
from pysatl_experiment.exception import ConfigValidationError
from pysatl_experiment.factory import (
    AbstractExperimentFactory,
    CLIApplicationFactory,
    ExperimentComponentsFactory,
    ExperimentProviderRegistry,
    SQLAlchemyExperimentProvider,
)
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemySessionManager
from pysatl_experiment.service import AbstractConfigParser, AbstractExperimentPlanner, AbstractExperimentStep
from pysatl_experiment.types.configuration import AbstractExperimentConfig, ConfigIssue, RawConfig
from pysatl_experiment.types.planning import ExperimentPlan, ExperimentPlanItem, ExperimentTask


# Only experiment-owned data belongs here; history and identity are added by the provider base.
RESULTS = Table(
    "example_integer_sum_result",
    MetaData(),
    Column("experiment_name", String(255), primary_key=True),
    Column("upper_bound", BigInteger, primary_key=True),
    Column("total", BigInteger, nullable=False),
)


class IntegerSumExperimentConfig(AbstractExperimentConfig):
    """Describe one bounded integer sum without requiring sample generation."""

    experiment_type: Literal["integer_sum"] = "integer_sum"
    storage_connection: Annotated[str, Field(min_length=1)]
    upper_bound: Annotated[int, Field(strict=True, ge=1, le=1_000_000)] = 10

    @property
    @override
    def kind(self) -> str:
        """Return the kind registered by this extension."""
        return "integer_sum"


class IntegerSumConfigParser(AbstractConfigParser[IntegerSumExperimentConfig]):
    """Validate normalized values without opening files or storage."""

    @override
    def parse(self, raw: RawConfig) -> IntegerSumExperimentConfig:
        """Convert Pydantic validation failures to framework configuration errors."""
        try:
            return IntegerSumExperimentConfig.model_validate(raw.to_dict())
        except ValidationError as error:
            raise ConfigValidationError(
                [
                    ConfigIssue(tuple(issue["loc"]), issue["type"], issue["msg"])
                    for issue in error.errors(include_input=False, include_context=False)
                ]
            ) from error


@dataclass(frozen=True)
class IntegerSumTask(ExperimentTask):
    """Identify one calculation without carrying stored rows or services."""

    experiment_name: str
    upper_bound: int


class AbstractIntegerSumDAO(ABC):
    """Keep the planner and step independent of SQLAlchemy."""

    @abstractmethod
    def read(self, experiment_name: str, upper_bound: int) -> int | None:
        """Read a saved total, or return None when no result exists."""

    @abstractmethod
    def write(self, experiment_name: str, upper_bound: int, total: int) -> None:
        """Save a newly calculated total."""


class SQLAlchemyIntegerSumDAO(AbstractIntegerSumDAO):
    """Use short sessions and an explicit empty-state rule during inspection."""

    def __init__(self, sessions: SQLAlchemySessionManager, *, inspection: bool = False) -> None:
        self._sessions, self._inspection = sessions, inspection

    @override
    def read(self, experiment_name: str, upper_bound: int) -> int | None:
        """Inspect existing data without initializing the result table."""
        with self._sessions.session() as session:
            if self._inspection and not inspect(session.connection()).has_table(RESULTS.name):
                return None
            value = session.execute(
                select(RESULTS.c.total).where(
                    RESULTS.c.experiment_name == experiment_name,
                    RESULTS.c.upper_bound == upper_bound,
                )
            ).scalar_one_or_none()
            return int(value) if value is not None else None

    @override
    def write(self, experiment_name: str, upper_bound: int, total: int) -> None:
        """Commit one result; the application lifecycle serializes runs by name."""
        with self._sessions.transaction() as session:
            session.execute(
                insert(RESULTS).values(
                    experiment_name=experiment_name,
                    upper_bound=upper_bound,
                    total=total,
                )
            )


class IntegerSumExperimentPlanner(AbstractExperimentPlanner[IntegerSumExperimentConfig]):
    """Reuse a result only when both its experiment name and input match."""

    def __init__(self, results: AbstractIntegerSumDAO) -> None:
        self._results = results

    @override
    def plan(self, config: IntegerSumExperimentConfig) -> ExperimentPlan:
        """Schedule a missing calculation without writing any data."""
        if self._results.read(config.experiment_name, config.upper_bound) is not None:
            return ExperimentPlan()
        task = IntegerSumTask(config.experiment_name, config.upper_bound)
        return ExperimentPlan((ExperimentPlanItem("calculate", task),))


class IntegerSumCalculationStep(AbstractExperimentStep):
    """Calculate a prepared sum in constant memory and save its result."""

    def __init__(self, results: AbstractIntegerSumDAO) -> None:
        self._results = results

    @override
    def execute(self, task: ExperimentTask) -> None:
        """Execute only this step's task, without deciding subsequent work."""
        if not isinstance(task, IntegerSumTask):
            raise TypeError("IntegerSumCalculationStep requires IntegerSumTask")
        total = task.upper_bound * (task.upper_bound + 1) // 2
        self._results.write(task.experiment_name, task.upper_bound, total)


class IntegerSumExperimentProvider(SQLAlchemyExperimentProvider[IntegerSumExperimentConfig]):
    """Connect configuration, planning, calculation, schema, and full deletion."""

    @property
    @override
    def kind(self) -> str:
        """Return the same identifier as the configuration model."""
        return "integer_sum"

    @override
    def create_config_parser(self) -> AbstractConfigParser[IntegerSumExperimentConfig]:
        """Supply the extension's parser."""
        return IntegerSumConfigParser()

    @override
    def storage_connection(self, config: IntegerSumExperimentConfig) -> str:
        """Extract storage without adding storage fields to the framework base config."""
        return config.storage_connection

    @override
    def owned_tables(self) -> Sequence[Table]:
        """Declare result ownership for schema creation and permanent deletion."""
        return (RESULTS,)

    @override
    def create_draft(self, name: str) -> RawConfig:
        """Supply a starter document without requiring a packaged JSON template."""
        return RawConfig(
            {
                "experiment_name": name,
                "experiment_type": self.kind,
                "storage_connection": "sqlite:///results.sqlite",
                "upper_bound": 10,
            }
        )

    @override
    def assemble(
        self,
        config: IntegerSumExperimentConfig,
        sessions: SQLAlchemySessionManager,
        *,
        inspection: bool = False,
    ) -> AbstractExperimentFactory[IntegerSumExperimentConfig]:
        """Reuse the same planner construction for inspection and actual execution."""
        results = SQLAlchemyIntegerSumDAO(sessions, inspection=inspection)
        planner = IntegerSumExperimentPlanner(results)

        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            return {"calculate": IntegerSumCalculationStep(results)}

        return ExperimentComponentsFactory(self.create_config_parser(), planner, steps)


# This application deliberately registers only the example kind.
application_factory = CLIApplicationFactory(
    providers=ExperimentProviderRegistry([IntegerSumExperimentProvider()]),
)
cli = create_cli(application_factory.create)


if __name__ == "__main__":
    cli(args=["--help"] if len(sys.argv) == 1 else None)
