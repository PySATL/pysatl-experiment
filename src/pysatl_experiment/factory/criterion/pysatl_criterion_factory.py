"""Resolve installed criterion constructors without calculating observations."""

from __future__ import annotations

import inspect
import json
from enum import Enum
from importlib.metadata import version
from typing import TYPE_CHECKING

from pydantic import JsonValue
from typing_extensions import override

from pysatl_experiment.exception.criterion_resolution_error import CriterionResolutionError
from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.service.criterion.pysatl_criterion import PysatlCriterion
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


if TYPE_CHECKING:
    from pysatl_criterion.statistics import AbstractGoodnessOfFitStatistic


class PysatlCriterionFactory(AbstractCriterionFactory):
    """Use explicit unknown hypothesis parameters and JSON algorithm options.

    The reserved constructor argument 'parameters' contains fixed null-hypothesis
    coordinates in the family's default parameterization. Missing coordinates
    remain unknown; generator defaults are never used for a hypothesis.
    Non-JSON defaults and opaque extension objects require a dedicated adapter.
    """

    def __init__(self) -> None:
        self._revision = ";".join(
            ["criterion-adapter-v1", *(f"{p}={version(p)}" for p in ("pysatl-criterion", "numpy", "scipy"))]
        )

    @override
    def resolve(self, hypothesis: str, config: CriterionConfig) -> ResolvedCriterionSpec:
        """Validate effective constructor arguments and snapshot their defaults."""
        _, spec = self._resolve(hypothesis, config)
        return spec

    @override
    def create(self, spec: ResolvedCriterionSpec) -> AbstractCriterion:
        """Reject stale revisions, implementation substitutions, and incomplete defaults."""
        return PysatlCriterion(self.create_native(spec))

    def create_native(self, spec: ResolvedCriterionSpec) -> AbstractGoodnessOfFitStatistic:
        """Create a validated native instance for backend-specific calibration integration."""
        if spec.backend != "pysatl-criterion" or spec.implementation_revision != self._revision:
            raise CriterionResolutionError("Incompatible criterion backend or revision")
        native, actual = self._resolve(
            spec.hypothesis,
            CriterionConfig(criterion_code=spec.criterion_code, parameters=json.loads(spec.parameters_json)),
        )
        if actual != spec:
            raise CriterionResolutionError("Installed criterion does not match the resolved specification")
        return native

    def _resolve(
        self, hypothesis: str, config: CriterionConfig
    ) -> tuple[AbstractGoodnessOfFitStatistic, ResolvedCriterionSpec]:
        from pysatl_criterion import DistributionType
        from pysatl_criterion.utils.statistic import get_available_criteria

        try:
            matches = [
                cls
                for cls in get_available_criteria(DistributionType(hypothesis))
                if cls.short_code() == config.criterion_code
            ]
            if len(matches) != 1:
                raise ValueError("Criterion code must resolve to exactly one implementation")
            cls = matches[0]
            parameters: dict[str, JsonValue | Enum] = dict(config.parameters)
            fixed = parameters.pop("parameters", {})
            if not isinstance(fixed, dict):
                raise ValueError("Hypothesis parameters must be an object")
            numeric: dict[str, float] = {}
            for name, value in fixed.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("Fixed hypothesis parameters must be numeric")
                numeric[name] = float(value)
            schema = cls.distribution().default_parameterization()
            null_parameters = schema.parse(numeric, fill_defaults=False)
            signature = inspect.signature(cls)
            for name, parameter in signature.parameters.items():
                if isinstance(parameter.default, Enum) and name in parameters:
                    parameters[name] = type(parameter.default)(parameters[name])
            bound = signature.bind(null_parameters, **parameters)
            bound.apply_defaults()
            native = cls(*bound.args, **bound.kwargs)
            effective: dict[str, JsonValue] = {
                name: value.value if isinstance(value, Enum) else value for name, value in bound.arguments.items()
            }
            effective["parameters"] = {parameter.name: value for parameter, value in null_parameters.items()}
            spec = ResolvedCriterionSpec(
                backend="pysatl-criterion",
                hypothesis=hypothesis,
                criterion_code=config.criterion_code,
                implementation_id=f"{cls.__module__}.{cls.__qualname__}",
                implementation_revision=self._revision,
                parameters_json=json.dumps(effective, allow_nan=False),
            )
            return native, spec
        except (ValueError, TypeError, KeyError) as error:
            raise CriterionResolutionError(
                f"Cannot resolve criterion {config.criterion_code!r} for {hypothesis!r}"
            ) from error
