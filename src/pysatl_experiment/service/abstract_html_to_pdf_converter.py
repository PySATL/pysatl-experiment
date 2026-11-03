"""Replaceable conversion of a rendered HTML document into PDF."""

from abc import ABC, abstractmethod
from pathlib import Path


class AbstractHTMLToPDFConverter(ABC):
    """Keep document conversion independent of experiment data and templates."""

    @abstractmethod
    def convert(self, source: Path, destination: Path) -> None:
        """Convert UTF-8 HTML without replacing an existing PDF on failure."""
