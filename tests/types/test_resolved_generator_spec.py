"""Immutable canonical generator metadata used in identities and process tasks."""

import pickle
from dataclasses import replace

import pytest

from pysatl_experiment.types.generation import ResolvedGeneratorSpec


@pytest.fixture
def spec() -> ResolvedGeneratorSpec:
    return ResolvedGeneratorSpec("custom", "normal", "custom.Normal", "v1", (("var", 1.0), ("mean", -0.0)))


def test_parameters_are_canonical_and_specs_are_serializable(spec: ResolvedGeneratorSpec) -> None:
    assert spec.parameters == (("mean", 0.0), ("var", 1.0))
    assert spec == replace(spec, parameters=(("mean", 0.0), ("var", 1.0)))
    # Only a locally produced test object is deserialized.
    restored = pickle.loads(pickle.dumps(spec))  # noqa: S301
    assert restored == spec


@pytest.mark.parametrize("name", ["backend", "distribution_type", "implementation_id", "implementation_revision"])
def test_identity_fields_cannot_be_empty(spec: ResolvedGeneratorSpec, name: str) -> None:
    with pytest.raises(ValueError, match=name):
        replace(
            spec,
            backend=" " if name == "backend" else spec.backend,
            distribution_type=" " if name == "distribution_type" else spec.distribution_type,
            implementation_id=" " if name == "implementation_id" else spec.implementation_id,
            implementation_revision=" " if name == "implementation_revision" else spec.implementation_revision,
        )


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True])
def test_parameters_must_be_finite_numbers(spec: ResolvedGeneratorSpec, value: float) -> None:
    with pytest.raises(ValueError):
        replace(spec, parameters=(("var", value),))


def test_duplicate_parameter_names_are_rejected(spec: ResolvedGeneratorSpec) -> None:
    with pytest.raises(ValueError, match="unique"):
        replace(spec, parameters=(("var", 1.0), ("var", 2.0)))
