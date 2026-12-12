"""Registered formats and path strategies work across the complete CLI lifecycle."""

import json
from pathlib import Path

from click.testing import CliRunner, Result
from typing_extensions import override

from pysatl_experiment.cli import create_cli
from pysatl_experiment.factory import (
    CLIApplicationFactory,
    CriticalValueExperimentProvider,
    ExperimentProviderRegistry,
)
from pysatl_experiment.service import AbstractConfigPathResolver
from pysatl_experiment.service.configuration import (
    ConfigDocumentWriter,
    ConfigLoader,
    ConfigPathResolver,
    JsonConfigReader,
)
from pysatl_experiment.types.configuration import RawConfig


class RecordingPaths(AbstractConfigPathResolver):
    def __init__(self) -> None:
        self.sources: list[Path] = []

    @override
    def resolve(self, raw: RawConfig, source_path: Path) -> RawConfig:
        self.sources.append(source_path)
        return ConfigPathResolver().resolve(raw, source_path)


def test_registered_format_and_paths_cover_init_run_export_registration_and_delete(tmp_path: Path) -> None:
    paths = RecordingPaths()
    factory = CLIApplicationFactory(
        loader=ConfigLoader({".custom": JsonConfigReader()}),
        writer=ConfigDocumentWriter({".custom": lambda raw: json.dumps(raw.to_dict())}),
        providers=ExperimentProviderRegistry([CriticalValueExperimentProvider(path_resolver=paths)]),
    )
    command = create_cli(factory.create)
    registry = tmp_path / "registry.sqlite"
    source = tmp_path / "critical.custom"

    def invoke(*arguments: str, input_text: str | None = None) -> Result:
        result = CliRunner().invoke(command, ["--registry", str(registry), *arguments], input=input_text)
        assert result.exit_code == 0, result.output
        return result

    invoke("init", str(source), "--type", "critical_value")
    raw = json.loads(source.read_text())
    raw["generate"] = {"seed": 42, "samples_count": 4, "sample_sizes": [8]}
    source.write_text(json.dumps(raw))
    invoke("validate", str(source))
    invoke("plan", str(source), "--json")
    assert not registry.exists()
    application = factory.create(registry)
    first = application.registration.register(source)
    assert application.registration.register(source) == first
    invoke("register", str(source))
    outcome = json.loads(invoke("run", str(source), "--json").stdout)
    assert outcome["status"] == "succeeded"
    exported = tmp_path / "restored.custom"
    invoke("config", "export", "critical", "--execution", outcome["execution_id"], "--output", str(exported))
    assert json.loads(exported.read_text())["experiment_name"] == "critical"
    invoke("delete", "critical", input_text="y\n")
    assert not source.exists()
    assert exported.exists()
    assert source in paths.sources and exported in paths.sources
