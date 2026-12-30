"""Resolve defaults and reconstruct compatible installed library generators."""

from dataclasses import replace

import numpy as np
import pytest
from numpy.typing import NDArray

from pysatl_experiment.exception import GeneratorResolutionError, SampleGenerationError
from pysatl_experiment.factory import AbstractSampleGeneratorFactory, PysatlSampleGeneratorFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.service import AbstractSampleGenerator
from pysatl_experiment.service.generation import IndexedSampleGenerator
from pysatl_experiment.service.planning import ResolvedTimeComplexityIdentityService
from pysatl_experiment.types.configuration import DistributionConfig


def test_contracts_are_abstract() -> None:
    for contract in (AbstractSampleGenerator, AbstractSampleGeneratorFactory):
        with pytest.raises(TypeError):
            contract()  # type: ignore[abstract]


def test_defaults_are_resolved_without_sampling(monkeypatch: pytest.MonkeyPatch) -> None:
    from pysatl_criterion.generator.generators import NormalGenerator

    def forbidden_draw(
        self: NormalGenerator, size: int, random_state: np.random.Generator | None = None
    ) -> NDArray[np.float64]:
        raise AssertionError("Resolution must not generate a sample")

    monkeypatch.setattr(NormalGenerator, "generate", forbidden_draw)
    factory = PysatlSampleGeneratorFactory()
    implicit = factory.resolve(DistributionConfig(distribution_type="normal"))
    explicit = factory.resolve(
        DistributionConfig(distribution_type="normal", distribution_params={"var": 1.0, "mean": 0.0})
    )
    assert implicit == explicit
    assert dict(implicit.parameters) == {"mean": 0.0, "var": 1.0}
    assert implicit.backend == "pysatl-criterion"
    assert implicit.implementation_id.endswith(".NormalGenerator")
    assert "pysatl-criterion=" in implicit.implementation_revision
    assert "numpy=" in implicit.implementation_revision
    assert "scipy=" in implicit.implementation_revision


@pytest.mark.parametrize(
    "distribution,parameters",
    [
        ("normal", {}),
        ("laplace", {"t": 0.0, "s": 1.0}),
        ("uniform", {}),
        ("exponential", {}),
        ("beta", {}),
        ("gamma", {}),
    ],
)
def test_factory_creates_generator_with_explicit_reproducible_rng(
    distribution: str, parameters: dict[str, float]
) -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type=distribution, distribution_params=parameters))
    generator = factory.create(spec)
    first = generator.generate(16, np.random.Generator(np.random.PCG64(42)))
    second = generator.generate(16, np.random.Generator(np.random.PCG64(42)))
    assert first == second
    assert first.size == 16
    assert first.values.dtype == np.float64
    assert not first.values.flags.writeable


def test_unknown_distribution_produces_framework_error() -> None:
    with pytest.raises(GeneratorResolutionError, match="Cannot resolve"):
        PysatlSampleGeneratorFactory().resolve(DistributionConfig(distribution_type="unknown-distribution"))


def test_unknown_constructor_parameter_produces_framework_error() -> None:
    with pytest.raises(GeneratorResolutionError):
        PysatlSampleGeneratorFactory().resolve(
            DistributionConfig(distribution_type="normal", distribution_params={"unknown": 1.0})
        )


@pytest.mark.parametrize("field", ["backend", "implementation_id", "implementation_revision"])
def test_incompatible_resolved_specs_cannot_be_created(field: str) -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    stale = replace(
        spec,
        backend="different-backend" if field == "backend" else spec.backend,
        implementation_id="different-implementation" if field == "implementation_id" else spec.implementation_id,
        implementation_revision="different-revision"
        if field == "implementation_revision"
        else spec.implementation_revision,
    )
    with pytest.raises(GeneratorResolutionError):
        factory.create(stale)


def test_incomplete_spec_cannot_silently_use_constructor_defaults() -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal"))
    with pytest.raises(GeneratorResolutionError, match="does not match"):
        factory.create(replace(spec, parameters=()))


def test_library_domain_errors_are_reported_at_generation_if_constructor_accepts_them() -> None:
    factory = PysatlSampleGeneratorFactory()
    spec = factory.resolve(DistributionConfig(distribution_type="normal", distribution_params={"var": -1.0}))
    with np.errstate(invalid="ignore"), pytest.raises(SampleGenerationError):
        factory.create(spec).generate(4, np.random.default_rng(42))


def test_resolved_planning_identity_matches_generation_and_normalizes_defaults() -> None:
    factory = PysatlSampleGeneratorFactory()
    identity = ResolvedTimeComplexityIdentityService(
        factory,
        criterion_factory=PysatlCriterionFactory(),
        measurement_environment="test-environment",
    )
    implicit = DistributionConfig(distribution_type="normal")
    explicit = DistributionConfig(distribution_type="normal", distribution_params={"mean": 0.0, "var": 1.0})
    spec = factory.resolve(implicit)
    generator = IndexedSampleGenerator(factory.create(spec), spec, 42, purpose=IndexedSampleGenerator.MEASUREMENT)
    assert identity.create_series_id(implicit, 42) == generator.series_id
    assert identity.create_series_id(explicit, 42) == generator.series_id
    assert identity.create_series_id(implicit, 43) != generator.series_id
