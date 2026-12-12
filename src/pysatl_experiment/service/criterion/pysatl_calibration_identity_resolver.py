"""Extract native calibration identity without leaking library types into planning."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

from typing_extensions import override

from pysatl_experiment.service.abstract_calibration_identity_resolver import AbstractCalibrationIdentityResolver
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec
from pysatl_experiment.types.critical_value.alternative_direction import AlternativeDirection
from pysatl_experiment.types.critical_value.calibration_identity import CalibrationIdentity
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


if TYPE_CHECKING:
    from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory


class PysatlCalibrationIdentityResolver(AbstractCalibrationIdentityResolver):
    """Honor library storage guards, full criterion codes, and declared alternatives."""

    def __init__(self, factory: PysatlCriterionFactory) -> None:
        self._factory = factory

    @override
    def resolve(
        self, criterion: ResolvedCriterionSpec, generator: ResolvedGeneratorSpec, sample_size: int
    ) -> CalibrationIdentity:
        from pysatl_criterion.persistence.models.distribution_key import DistributionKey

        if criterion.hypothesis != generator.distribution_type:
            raise ValueError("Calibration generator does not match the null hypothesis family")
        native = self._factory.create_native(criterion)
        key = DistributionKey.from_statistic(native, sample_size)
        generated = dict(generator.parameters)
        for name, value in key.criterion_parameters.items():
            if generated.get(name) != value:
                raise ValueError(f"Generator does not satisfy fixed null parameter {name!r}")
        alternative = native.alternative().type().value
        if alternative not in ("left", "right", "two_tailed"):
            raise ValueError("Unsupported critical-area direction")
        return CalibrationIdentity(
            key.criterion_code,
            tuple(sorted(key.criterion_parameters.items())),
            json.dumps(key.criterion_configuration, sort_keys=True, allow_nan=False),
            sample_size,
            cast(AlternativeDirection, alternative),
        )
