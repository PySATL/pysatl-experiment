"""Resolve installed pysatl-criterion generators with explicit compatibility metadata."""

from __future__ import annotations

from importlib.metadata import version
from typing import TYPE_CHECKING

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory
from pysatl_experiment.service.abstract_sample_generator import AbstractSampleGenerator
from pysatl_experiment.service.generation.pysatl_sample_generator import PysatlSampleGenerator
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


if TYPE_CHECKING:
    from pysatl_criterion.generator.model import AbstractRVSGenerator


class PysatlSampleGeneratorFactory(AbstractSampleGeneratorFactory):
    """Use library discovery without importing it during configuration parsing.

    Resolution constructs a temporary generator to obtain complete parameters,
    but does not draw samples or open storage. Parameter restrictions not checked
    by the library constructor can still fail during actual generation.
    """

    def __init__(self) -> None:
        self._revision = ";".join(
            [
                "pysatl-adapter-v1",
                *(f"{package}={version(package)}" for package in ("pysatl-criterion", "numpy", "scipy")),
            ]
        )

    @override
    def resolve(self, distribution: DistributionConfig) -> ResolvedGeneratorSpec:
        """Snapshot effective numeric parameters, implementation identity, and versions."""
        generator = self._native(distribution.distribution_type, distribution.distribution_params)
        try:
            return self._describe(generator)
        except (TypeError, ValueError) as error:
            raise GeneratorResolutionError("Generator returned invalid resolved metadata") from error

    @override
    def create(self, spec: ResolvedGeneratorSpec) -> AbstractSampleGenerator:
        """Create a framework generator from a resolved specification."""
        return PysatlSampleGenerator(self.create_native(spec))

    def create_native(self, spec: ResolvedGeneratorSpec) -> AbstractRVSGenerator:
        """Create a validated native generator for the library Monte Carlo resolver."""
        if spec.backend != "pysatl-criterion" or spec.implementation_revision != self._revision:
            raise GeneratorResolutionError("Generator specification is incompatible with this backend or revision")
        generator = self._native(spec.distribution_type, dict(spec.parameters))
        if self._describe(generator) != spec:
            raise GeneratorResolutionError("Installed generator does not match the resolved specification")
        return generator

    def _describe(self, generator: AbstractRVSGenerator) -> ResolvedGeneratorSpec:
        implementation = type(generator)
        return ResolvedGeneratorSpec(
            backend="pysatl-criterion",
            distribution_type=generator.distribution_type().value,
            implementation_id=f"{implementation.__module__}.{implementation.__qualname__}",
            implementation_revision=self._revision,
            parameters=tuple(generator.parameters().items()),
        )

    @staticmethod
    def _native(distribution_type: str, parameters: dict[str, float]) -> AbstractRVSGenerator:
        from pysatl_criterion import DistributionType
        from pysatl_criterion.utils.generator import get_available_generator

        try:
            return get_available_generator(DistributionType(distribution_type), dict(parameters))
        except (ValueError, TypeError, StopIteration) as error:
            raise GeneratorResolutionError(
                f"Cannot resolve generator for distribution {distribution_type!r}"
            ) from error
