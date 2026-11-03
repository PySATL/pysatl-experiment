"""Read YAML configuration using a safe loader."""

import yaml
from typing_extensions import override

from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.service.abstract_config_reader import AbstractConfigReader
from pysatl_experiment.service.configuration.unique_safe_loader import UniqueSafeLoader
from pysatl_experiment.types.configuration.raw_config import RawConfig


class YamlConfigReader(AbstractConfigReader):
    """Decode one YAML mapping without interpreting experiment fields."""

    @override
    def read(self, content: str) -> RawConfig:
        """Reject unsafe tags, duplicate keys, syntax errors, and non-mapping roots."""
        try:
            values = yaml.load(content, Loader=UniqueSafeLoader)  # noqa: S506 -- SafeLoader subclass.
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            raise ConfigReadError(
                "Invalid YAML document",
                line=mark.line + 1 if mark else None,
                column=mark.column + 1 if mark else None,
            ) from error
        if not isinstance(values, dict):
            raise ConfigReadError("Expected a mapping at the document root")
        return RawConfig(values)
