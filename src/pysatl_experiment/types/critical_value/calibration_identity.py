"""Serializable bridge to a library-compatible calibration identity."""

import json
from dataclasses import dataclass
from math import isfinite

from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection


@dataclass(frozen=True)
class CalibrationIdentity:
    """Keep exact library code, null coordinates, algorithm configuration, and tail."""

    criterion_code: str
    parameters: tuple[tuple[str, float], ...]
    configuration_json: str
    sample_size: int
    alternative: AlternativeDirection

    def __post_init__(self) -> None:
        """Reject malformed calibration metadata before planning or publication."""
        if not self.criterion_code.strip() or isinstance(self.sample_size, bool) or self.sample_size <= 0:
            raise ValueError("Calibration requires a code and positive sample size")
        if self.alternative not in ("left", "right", "two_tailed"):
            raise ValueError("Unknown calibration alternative")
        if not isinstance(json.loads(self.configuration_json), dict):
            raise ValueError("Calibration configuration must be a JSON object")
        if len({name for name, _ in self.parameters}) != len(self.parameters):
            raise ValueError("Calibration parameter names must be unique")
        if any(not name.strip() or isinstance(value, bool) or not isfinite(value) for name, value in self.parameters):
            raise ValueError("Calibration parameters must be finite named values")
