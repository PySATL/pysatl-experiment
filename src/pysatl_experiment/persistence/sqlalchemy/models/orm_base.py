"""Common SQLAlchemy metadata for the new persistence implementation."""

from sqlalchemy.orm import DeclarativeBase


class ORMBase(DeclarativeBase):
    """Share metadata across explicitly registered persistence models."""
