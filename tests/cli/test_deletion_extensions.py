"""One provider registration supplies extension commands, schema, and cleanup."""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, select
from typing_extensions import override

from pysatl_experiment.factory import (
    AbstractExperimentFactory,
    CLIApplicationFactory,
    ExperimentComponentsFactory,
    ExperimentProviderRegistry,
    SQLAlchemyExperimentProvider,
)
from pysatl_experiment.persistence.sqlalchemy.models import ExecutionScopeORM
from pysatl_experiment.persistence.sqlalchemy.sql_alchemy_session_manager import SQLAlchemySessionManager
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep
from pysatl_experiment.types.configuration import AbstractExperimentConfig, RawConfig
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan


class ExtensionConfig(AbstractExperimentConfig):
    database: str

    @property
    @override
    def kind(self) -> str:
        return "extension"


class ExtensionParser(AbstractConfigParser[ExtensionConfig]):
    @override
    def parse(self, raw: RawConfig) -> ExtensionConfig:
        return ExtensionConfig.model_validate(raw.to_dict())


class EmptyPlanner(AbstractExperimentPlanner[ExtensionConfig]):
    @override
    def plan(self, config: ExtensionConfig) -> ExperimentPlan:
        return ExperimentPlan()


class ExtensionProvider(SQLAlchemyExperimentProvider[ExtensionConfig]):
    def __init__(self, table: Table) -> None:
        super().__init__()
        self.table = table

    @property
    @override
    def kind(self) -> str:
        return "extension"

    @override
    def create_config_parser(self) -> AbstractConfigParser[ExtensionConfig]:
        return ExtensionParser()

    @override
    def storage_connection(self, config: ExtensionConfig) -> str:
        return config.database

    @override
    def owned_tables(self) -> Sequence[Table]:
        return (self.table,)

    @override
    def create_draft(self, name: str) -> RawConfig:
        return RawConfig({"experiment_name": name, "experiment_type": self.kind, "database": "sqlite://"})

    @override
    def assemble(
        self, config: ExtensionConfig, sessions: SQLAlchemySessionManager, *, inspection: bool = False
    ) -> AbstractExperimentFactory[ExtensionConfig]:
        def steps(execution_id: int | None) -> Mapping[str, AbstractExperimentStep]:
            return {}

        return ExperimentComponentsFactory(self.create_config_parser(), EmptyPlanner(), steps)


def extension_table() -> Table:
    return Table(
        "extension_result", MetaData(), Column("id", Integer, primary_key=True), Column("experiment_name", String)
    )


def test_single_registration_covers_plan_run_schema_history_and_delete(tmp_path: Path) -> None:
    table = extension_table()
    provider = ExtensionProvider(table)
    source = tmp_path / "extension.json"
    database = tmp_path / "nested" / "data.sqlite"
    connection = f"sqlite:///{database}"
    source.write_text(json.dumps({"experiment_name": "owned", "experiment_type": "extension", "database": connection}))
    registry_path = tmp_path / "registry.sqlite"
    application = CLIApplicationFactory(providers=ExperimentProviderRegistry([provider])).create(registry_path)
    assert application.commands.kinds == ("extension",)
    from pysatl_experiment.service.configuration import ConfigLoader

    loaded = ConfigLoader().load(source)
    handler = application.commands.get("extension")
    assert not handler.plan(loaded).items
    assert not database.parent.exists()
    assert not registry_path.exists()
    outcome = handler.run(loaded)
    assert outcome.status == "succeeded"
    engine = create_engine(connection)
    try:
        assert set(inspect(engine).get_table_names()) == {
            "alembic_version",
            "extension_result",
            "experiment_identity",
            "experiment_execution",
            "experiment_execution_step",
            "experiment_execution_scope",
        }
        with engine.begin() as session:
            session.execute(
                table.insert(), [{"id": 1, "experiment_name": "owned"}, {"id": 2, "experiment_name": "other"}]
            )
        record = application.deletion.find("owned")
        application.deletion.delete(record)
        assert not source.exists()
        assert database.exists()
        with engine.connect() as session:
            assert session.scalar(select(ExecutionScopeORM.execution_id)) is None
            assert list(session.scalars(select(table.c.experiment_name))) == ["other"]
        with pytest.raises(ValueError, match="Unknown experiment"):
            application.deletion.find("owned")
    finally:
        engine.dispose()


def test_duplicate_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate experiment provider"):
        ExperimentProviderRegistry([ExtensionProvider(extension_table()), ExtensionProvider(extension_table())])
