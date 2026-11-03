"""Load files through replaceable format readers."""

from collections.abc import Mapping
from pathlib import Path

from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.service.abstract_config_reader import AbstractConfigReader
from pysatl_experiment.service.configuration.json_config_reader import JsonConfigReader
from pysatl_experiment.service.configuration.yaml_config_reader import YamlConfigReader
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig


class ConfigLoader:
    """Select readers by extension and retain the absolute source file path."""

    def __init__(self, readers: Mapping[str, AbstractConfigReader] | None = None) -> None:
        self._readers = (
            dict(readers)
            if readers is not None
            else {
                ".json": JsonConfigReader(),
                ".yaml": YamlConfigReader(),
                ".yml": YamlConfigReader(),
            }
        )

    def load(self, path: str | Path) -> LoadedConfig:
        """Read UTF-8 text and return raw data with its absolute source path."""
        source = Path(path).expanduser().resolve()
        reader = self._readers.get(source.suffix.lower())
        if reader is None:
            raise ConfigReadError("Unsupported configuration format", source_path=source)
        try:
            content = source.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            raise ConfigReadError("Cannot read configuration file", source_path=source) from error
        return self.read(content, source)

    def read(self, content: str, source: Path) -> LoadedConfig:
        """Decode editor or file content through the same format registry."""
        reader = self._readers.get(source.suffix.lower())
        if reader is None:
            raise ConfigReadError("Unsupported configuration format", source_path=source)
        try:
            raw = reader.read(content)
        except ConfigReadError as error:
            raise ConfigReadError(error.message, source_path=source, line=error.line, column=error.column) from error
        return LoadedConfig(raw=raw, source_path=source)
