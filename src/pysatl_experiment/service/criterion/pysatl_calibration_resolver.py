"""Connect experiment calibration requests to the storage-first criterion chain."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import TYPE_CHECKING

from pysatl_criterion.persistence.models.distribution_key import DistributionKey
from pysatl_criterion.persistence.sqlalchemy.database import AlchemyDatabase
from typing_extensions import override

from pysatl_experiment.persistence.models.power_calibration import PowerCalibration
from pysatl_experiment.service.abstract_calibration_resolver import AbstractCalibrationResolver
from pysatl_experiment.service.criterion.unavailable_limit_distribution_resolver import (
    UnavailableLimitDistributionResolver,
)
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity


if TYPE_CHECKING:
    from pysatl_experiment.factory.criterion.pysatl_cached_decision_method_factory import (
        PysatlCachedDecisionMethodFactory,
    )
    from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory


class PysatlCalibrationResolver(AbstractCalibrationResolver):
    """Generate only absent sources; invalid or undersized stored sources remain errors."""

    def __init__(
        self, criteria: PysatlCriterionFactory, methods: PysatlCachedDecisionMethodFactory, database: AlchemyDatabase
    ) -> None:
        self._criteria, self._methods, self._database = criteria, methods, database

    @override
    def resolve(
        self,
        criterion: ResolvedCriterionSpec,
        identity: CalibrationIdentity,
        level: Decimal,
        *,
        minimum: int,
        maximum: int,
        allow_simulation: bool = True,
    ) -> PowerCalibration:
        """Resolve native bounds without recomputing an observed sample statistic."""
        if minimum <= 0 or maximum < minimum:
            raise ValueError("Invalid calibration source limits")
        native = self._criteria.create_native(criterion)
        key = DistributionKey(
            identity.criterion_code,
            dict(identity.parameters),
            identity.sample_size,
            json.loads(identity.configuration_json),
        )
        if (
            DistributionKey.from_statistic(native, identity.sample_size) != key
            or native.alternative().type().value != identity.alternative
        ):
            raise ValueError("Criterion does not match calibration identity")
        service = self._methods.create_service(
            minimum,
            max_statistics=maximum,
            minimum_statistics=minimum,
            resolver=None if allow_simulation else UnavailableLimitDistributionResolver(),
        )
        result = self._database.run(
            lambda: service.resolve_critical_values(native, identity.sample_size, (level,)), write=True
        )
        bounds = result.critical_values[0]
        if not minimum <= bounds.monte_carlo_count <= maximum:
            raise ValueError("Stored calibration does not satisfy source limits")
        return PowerCalibration(identity, level, bounds.monte_carlo_count, bounds.lower_value, bounds.upper_value)
