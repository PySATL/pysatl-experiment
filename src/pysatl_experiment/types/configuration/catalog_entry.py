"""Display metadata for a discoverable framework component."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogEntry:
    """Describe a component without constructing its working instance."""

    name: str
    description: str = ""
    hypothesis: str | None = None
    parameters: str | None = None
