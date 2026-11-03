"""Durable history of one attempt to execute a named experiment."""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class ExperimentExecution:
    """Keep the validated configuration and outcome independently of checkpoints."""

    execution_id: int
    experiment_name: str
    experiment_type: str
    source_path: Path
    configuration_json: str
    started_at: datetime
    status: Literal["running", "succeeded", "failed"] = "running"
    finished_at: datetime | None = None
    error: str | None = None
    report_paths: tuple[Path, ...] = ()

    def __post_init__(self) -> None:
        """Validate lifecycle snapshots and normalize timestamps to UTC."""
        if isinstance(self.execution_id, bool) or not 0 < self.execution_id < 2**128:
            raise ValueError("Execution identifier must be a positive UUID integer")
        if not self.experiment_name or not self.experiment_type or not self.source_path.is_absolute():
            raise ValueError("Execution requires experiment identity and an absolute configuration path")
        if self.started_at.tzinfo is None or (self.finished_at is not None and self.finished_at.tzinfo is None):
            raise ValueError("Execution timestamps must include a timezone")
        object.__setattr__(self, "started_at", self.started_at.astimezone(timezone.utc))
        if self.finished_at is not None:
            object.__setattr__(self, "finished_at", self.finished_at.astimezone(timezone.utc))
            if self.finished_at < self.started_at:
                raise ValueError("Execution cannot finish before it starts")
        if self.status == "running":
            if self.finished_at is not None or self.error is not None or self.report_paths:
                raise ValueError("Running execution cannot have a final outcome")
        elif self.status in ("succeeded", "failed"):
            if self.finished_at is None or (self.status == "failed") != bool(self.error):
                raise ValueError("Terminal execution requires a finish time and an error only on failure")
        else:
            raise ValueError("Unknown execution status")
