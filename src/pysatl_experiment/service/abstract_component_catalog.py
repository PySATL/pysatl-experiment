"""Replaceable discovery for user-facing component catalogs."""

from abc import ABC, abstractmethod

from pysatl_experiment.types.configuration.catalog_entry import CatalogEntry


class AbstractComponentCatalog(ABC):
    """Keep library discovery out of command functions."""

    @abstractmethod
    def criteria(self, hypothesis: str | None = None) -> tuple[CatalogEntry, ...]:
        """Describe available criteria, optionally restricted to a null family."""

    @abstractmethod
    def generators(self) -> tuple[CatalogEntry, ...]:
        """Describe available sample generators."""

    @abstractmethod
    def templates(self) -> tuple[CatalogEntry, ...]:
        """Describe bundled report templates."""
