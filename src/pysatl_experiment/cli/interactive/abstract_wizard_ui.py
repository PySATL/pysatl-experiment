"""Terminal-independent interaction contract for configuration wizards."""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence


class AbstractWizardUI(ABC):
    """Present choices and collect answers without owning configuration rules."""

    @abstractmethod
    def select(self, message: str, choices: Mapping[str, str], default: str | None = None) -> str:
        """Return a choice key while displaying its label."""

    @abstractmethod
    def checkbox(self, message: str, choices: Mapping[str, str], selected: Sequence[str] = ()) -> list[str]:
        """Return selected keys, including an empty selection."""

    @abstractmethod
    def text(self, message: str, default: str = "") -> str:
        """Collect textual input with an editable default."""

    @abstractmethod
    def show(self, message: str) -> None:
        """Display information or a recoverable validation error."""
