"""Persistent location and immutable identity of a named experiment."""

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4


@dataclass(frozen=True)
class ExperimentRegistration:
    """Associate one global name with its kind, configuration file, and database."""

    experiment_name: str
    experiment_type: str
    config_path: Path
    storage_connection: str
    registration_id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        """Require explicit identities and an absolute configuration location."""
        if not self.experiment_name.strip() or not self.experiment_type.strip() or not self.storage_connection:
            raise ValueError("Experiment registration requires a name, kind, and database URL")
        if not self.config_path.is_absolute():
            raise ValueError("Experiment registration requires an absolute configuration path")
