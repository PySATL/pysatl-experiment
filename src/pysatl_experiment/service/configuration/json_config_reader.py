"""Read JSON configuration documents without silently losing duplicate keys."""

import json
import math
from typing import Any, NoReturn

from typing_extensions import override

from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.service.abstract_config_reader import AbstractConfigReader
from pysatl_experiment.types.configuration.raw_config import RawConfig


class JsonConfigReader(AbstractConfigReader):
    """Decode JSON objects while preserving all experiment fields."""

    @override
    def read(self, content: str) -> RawConfig:
        """Reject invalid syntax, non-finite constants, and non-object roots."""
        try:
            values = json.loads(
                content,
                object_pairs_hook=self._unique_object,
                parse_constant=self._invalid_constant,
                parse_float=self._finite_float,
            )
        except json.JSONDecodeError as error:
            raise ConfigReadError(error.msg, line=error.lineno, column=error.colno) from error
        if not isinstance(values, dict):
            raise ConfigReadError("Expected an object at the document root")
        return RawConfig(values)

    @staticmethod
    def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, value in pairs:
            if key in values:
                raise ConfigReadError(f"Duplicate mapping key: {key}")
            values[key] = value
        return values

    @staticmethod
    def _invalid_constant(value: str) -> NoReturn:
        raise ConfigReadError(f"Non-finite JSON constant: {value}")

    @staticmethod
    def _finite_float(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ConfigReadError("JSON number exceeds the finite floating-point range")
        return number
