"""Create and inspect configuration documents through shared format dependencies."""

import json
from pathlib import Path

from pysatl_experiment.service.configuration.config_document_writer import ConfigDocumentWriter
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.experiment_command_registry import ExperimentCommandRegistry
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.utils.storage_connection import public_snapshot


class ConfigurationDocumentService:
    """Keep file formats and document validation out of CLI adapters."""

    def __init__(self, commands: ExperimentCommandRegistry, loader: ConfigLoader, writer: ConfigDocumentWriter) -> None:
        self._commands, self._loader, self._writer = commands, loader, writer

    def load(self, source: Path) -> LoadedConfig:
        """Load a source through the application's configured readers."""
        return self._loader.load(source)

    def validate(self, source: Path) -> AbstractExperimentConfig:
        """Return normalized, validated settings without initializing storage."""
        loaded = self.load(source)
        return self._commands.select(loaded).validate(loaded)

    def draft(self, destination: Path, kind: str, name: str) -> str:
        """Render editable starter content in the selected output format."""
        target = self._destination(destination)
        raw = self.draft_raw(kind, name)
        return self._writer.render(raw, target)

    def draft_raw(self, kind: str, name: str) -> RawConfig:
        """Return an editable source document from the registered provider."""
        return self._commands.get(kind).draft(name)

    def render(self, raw: RawConfig, destination: Path) -> str:
        """Render source values using the registered output format without writing."""
        return self._writer.render(raw, self._destination(destination))

    def create(self, destination: Path, content: str) -> Path:
        """Decode, validate and exclusively create an edited document."""
        target = self._destination(destination)
        loaded = self._loader.read(content, target)
        self._commands.select(loaded).validate(loaded)
        self._writer.write(loaded.raw, target)
        return target

    def export_snapshot(self, configuration_json: str, destination: Path) -> Path:
        """Validate a stored snapshot and write it in a registered format."""
        target = self._destination(destination)
        raw = RawConfig(json.loads(public_snapshot(configuration_json)))
        loaded = LoadedConfig(raw, target)
        self._commands.select(loaded).validate(loaded)
        self._writer.write(raw, target)
        return target

    @staticmethod
    def _destination(destination: Path) -> Path:
        target = destination.expanduser().resolve()
        if target.exists():
            raise ValueError(f"Configuration already exists: {target}")
        return target
