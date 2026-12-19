"""Write user-editable configuration documents without replacing existing files."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path

import yaml

from pysatl_experiment.types.configuration.raw_config import RawConfig


class ConfigDocumentWriter:
    """Serialize supported editable formats and create files exclusively."""

    def __init__(self, serializers: Mapping[str, Callable[[RawConfig], str]] | None = None) -> None:
        self._serializers = (
            dict(serializers)
            if serializers is not None
            else {
                ".json": self._json,
                ".yaml": self._yaml,
                ".yml": self._yaml,
            }
        )

    @staticmethod
    def _json(raw: RawConfig) -> str:
        return json.dumps(raw.to_dict(), indent=2, ensure_ascii=False) + "\n"

    @staticmethod
    def _yaml(raw: RawConfig) -> str:
        return yaml.safe_dump(raw.to_dict(), sort_keys=False, allow_unicode=True)

    def render(self, raw: RawConfig, destination: Path) -> str:
        """Choose a serializer from the destination extension."""
        serializer = self._serializers.get(destination.suffix.lower())
        if serializer is None:
            raise ValueError(f"Unsupported configuration output format; expected: {', '.join(self._serializers)}")
        return serializer(raw)

    def write(self, raw: RawConfig, destination: Path) -> None:
        """Create a document; callers validate it before writing."""
        content = self.render(raw, destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(content)
