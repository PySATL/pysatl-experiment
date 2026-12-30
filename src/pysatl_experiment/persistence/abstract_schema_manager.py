"""Contracts for initializing and checking experiment storage."""

from abc import ABC, abstractmethod


class AbstractSchemaManager(ABC):
    """Manage the schema selected by the storage provider."""

    @abstractmethod
    def validate_schema(self) -> None:
        """Check compatibility without changing the database."""

    @abstractmethod
    def create_schema(self) -> None:
        """Initialize new storage or add the selected tables at the current revision."""
