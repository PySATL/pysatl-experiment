"""Versioned identities derived from explicit benchmark specifications."""

import hashlib
import json

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.service.abstract_time_complexity_identity_service import AbstractTimeComplexityIdentityService
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig


class ConfigurationTimeComplexityIdentityService(AbstractTimeComplexityIdentityService):
    """Hash explicit configuration and caller-supplied compatibility revisions.

    Revisions must cover implementation versions and resolved generator/criterion
    defaults. measurement_environment must describe conditions relevant to timing
    reuse, including library versions and hardware. No library discovery occurs.
    Equivalent but differently spelled specifications may conservatively receive
    different identities. Extensions can replace this service to resolve defaults.
    """

    def __init__(self, *, generator_revision: str, criterion_revision: str, measurement_environment: str) -> None:
        for value in (generator_revision, criterion_revision, measurement_environment):
            if not value.strip():
                raise ValueError("Identity revisions and measurement environment must be nonempty")
        self._generator_revision = generator_revision
        self._criterion_revision = criterion_revision
        self._environment = measurement_environment

    @override
    def create_series_id(self, distribution: DistributionConfig, seed: int) -> str:
        """Include distribution, seed, and the generation implementation revision."""
        return self._identifier(
            "series-v1",
            {"distribution": distribution.model_dump(mode="json"), "seed": seed, "revision": self._generator_revision},
        )

    @override
    def create_criterion_id(self, hypothesis: str, criterion: CriterionConfig) -> str:
        """Include the resolved hypothesis and all explicit constructor parameters."""
        return self._identifier(
            "criterion-v1",
            {
                "hypothesis": hypothesis,
                "criterion": criterion.model_dump(mode="json"),
                "revision": self._criterion_revision,
            },
        )

    @override
    def create_measurement_id(self, measurement: MeasurementConfig) -> str:
        """Conservatively include the complete protocol and timing environment."""
        return self._identifier(
            "measurement-v1",
            {
                "measurement": measurement.model_dump(mode="json"),
                "environment": self._environment,
                "implementation": "isolated-statistic-timing-v1",
            },
        )

    @staticmethod
    def _identifier(namespace: str, payload: dict[str, JsonValue]) -> str:
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        return f"{namespace}:{hashlib.sha256(serialized.encode('utf-8')).hexdigest()}"
