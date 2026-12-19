"""Resolved generator metadata without a live library object."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ResolvedGeneratorSpec:
    """Describe an implementation and its complete numeric constructor parameters.

    Parameters are stored as sorted immutable pairs for stable identities and
    process serialization. Backend names remain open to external factories.
    """

    backend: str
    distribution_type: str
    implementation_id: str
    implementation_revision: str
    parameters: tuple[tuple[str, float], ...]

    def __post_init__(self) -> None:
        """Validate identity metadata and snapshot canonical numeric parameters."""
        for name in ("backend", "distribution_type", "implementation_id", "implementation_revision"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a nonempty string")
        parameters: list[tuple[str, float]] = []
        for name, value in self.parameters:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Generator parameter names must be nonempty strings")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Generator parameters must be finite real numbers")
            parameters.append((name, 0.0 if value == 0 else float(value)))
        if len({name for name, _ in parameters}) != len(parameters):
            raise ValueError("Generator parameter names must be unique")
        object.__setattr__(self, "parameters", tuple(sorted(parameters)))
