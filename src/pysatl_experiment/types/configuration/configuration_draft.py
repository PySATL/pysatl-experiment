"""Editable, potentially incomplete configuration documents."""

from copy import deepcopy
from typing import cast

from pydantic import JsonValue

from pysatl_experiment.types.configuration.raw_config import RawConfig


class ConfigurationDraft:
    """Keep unfinished source values independent of validated internal models."""

    def __init__(self, raw: RawConfig) -> None:
        self.values = cast(dict[str, JsonValue], raw.to_dict())

    def snapshot(self) -> "ConfigurationDraft":
        """Copy source values before editing a section."""
        return ConfigurationDraft(RawConfig(deepcopy(self.values)))

    def to_raw(self) -> RawConfig:
        """Return source values without interpreting or resolving paths."""
        return RawConfig(self.values)

    def mapping(self, name: str) -> dict[str, JsonValue]:
        """Read a mapping section, defaulting an absent section to empty."""
        value = self.values.get(name, {})
        if not isinstance(value, dict):
            raise ValueError(f"{name} must be a mapping")
        return deepcopy(value)

    def items(self, name: str) -> list[JsonValue]:
        """Read a repeated section without exposing its mutable values."""
        value = self.values.get(name, [])
        if not isinstance(value, list):
            raise ValueError(f"{name} must be a list")
        return deepcopy(value)
