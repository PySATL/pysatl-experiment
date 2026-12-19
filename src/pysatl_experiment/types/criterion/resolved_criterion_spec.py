"""Immutable implementation description for a criterion."""

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ResolvedCriterionSpec:
    """Snapshot a backend, hypothesis, implementation, and JSON constructor arguments."""

    backend: str
    hypothesis: str
    criterion_code: str
    implementation_id: str
    implementation_revision: str
    parameters_json: str

    def __post_init__(self) -> None:
        """Normalize JSON objects and reject nonfinite or unsupported parameter data."""
        for name in ("backend", "hypothesis", "criterion_code", "implementation_id", "implementation_revision"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a nonempty string")
        try:
            parameters = json.loads(self.parameters_json)
            if not isinstance(parameters, dict):
                raise ValueError("Criterion parameters must be a JSON object")
            canonical = json.dumps(parameters, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError) as error:
            raise ValueError("Invalid criterion parameters JSON") from error
        object.__setattr__(self, "parameters_json", canonical)

    @property
    def criterion_id(self) -> str:
        """Identify the full resolved specification independently of execution settings."""
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return "resolved-criterion-v1:" + hashlib.sha256(payload.encode()).hexdigest()
