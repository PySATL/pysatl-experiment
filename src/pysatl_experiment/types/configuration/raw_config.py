"""Unvalidated configuration documents."""

from collections.abc import Mapping
from copy import deepcopy
from typing import Any


class RawConfig:
    """Preserve source values without interpreting experiment fields."""

    def __init__(self, values: Mapping[str, Any]) -> None:
        if not isinstance(values, Mapping) or any(not isinstance(key, str) for key in values):
            raise TypeError("Configuration must be a mapping with string keys")
        self._values = deepcopy(dict(values))

    def get(self, name: str, default: object = None) -> object:
        """Return an independent value, or the supplied default for a missing key."""
        return deepcopy(self._values[name]) if name in self._values else default

    def has_field(self, name: str) -> bool:
        """Distinguish a missing field from an explicit null value."""
        return name in self._values

    def to_dict(self) -> dict[str, Any]:
        """Return an independent copy of the original document."""
        return deepcopy(self._values)
