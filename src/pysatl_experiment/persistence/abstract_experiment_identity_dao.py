"""Storage contract for immutable experiment kinds within a database."""

from abc import ABC, abstractmethod


class AbstractExperimentIdentityDAO(ABC):
    """Retain experiment ownership independently of generated data and results."""

    @abstractmethod
    def claim(self, name: str, kind: str) -> None:
        """Reserve a new identity or verify that the saved kind has not changed."""
