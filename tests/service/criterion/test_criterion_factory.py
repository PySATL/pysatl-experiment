"""Resolved criterion defaults, compatibility, and immutable sample calls."""

import json
import pickle
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest
from pydantic import JsonValue

from pysatl_experiment.exception import CriterionResolutionError
from pysatl_experiment.factory import PysatlCriterionFactory
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration import CriterionConfig
from pysatl_experiment.types.criterion import ResolvedCriterionSpec


def test_defaults_are_canonical_and_pickleable() -> None:
    factory = PysatlCriterionFactory()
    implicit = factory.resolve("normal", CriterionConfig(criterion_code="RJ"))
    explicit = factory.resolve(
        "normal",
        CriterionConfig(
            criterion_code="RJ",
            parameters={
                "weighted": False,
                "cte_alpha": "3/8",
                "parameters": {},
            },
        ),
    )
    assert implicit == explicit
    assert implicit.criterion_id == explicit.criterion_id
    assert pickle.loads(pickle.dumps(implicit)) == implicit  # noqa: S301
    assert json.loads(implicit.parameters_json)["parameters"] == {}
    changed = factory.resolve("normal", CriterionConfig(criterion_code="RJ", parameters={"weighted": True}))
    assert changed.criterion_id != implicit.criterion_id


def test_statistic_calls_preserve_sample_and_match_native_library() -> None:
    from pysatl_criterion import DistributionType
    from pysatl_criterion.utils.statistic import get_available_criteria

    factory = PysatlCriterionFactory()
    spec = factory.resolve("normal", CriterionConfig(criterion_code="SW"))
    criterion = factory.create(spec)
    other = factory.create(spec)
    assert criterion is not other
    sample = Sample(np.array([0.2, -1.0, 0.7, 2.4, 1.0, -0.8]))
    before = sample.values.tobytes()
    cls = next(cls for cls in get_available_criteria(DistributionType("normal")) if cls.short_code() == "SW")
    native = cls(cls.distribution().default_parameterization().parse({}))
    expected = native.execute_statistic(sample.values)
    assert criterion.execute_statistic(sample) == pytest.approx(expected)
    assert criterion.execute_statistic(sample) == pytest.approx(expected)
    assert sample.values.tobytes() == before
    assert not sample.values.flags.writeable


def test_known_hypothesis_parameters_remain_explicit() -> None:
    factory = PysatlCriterionFactory()
    with pytest.raises(CriterionResolutionError):
        factory.resolve("normal", CriterionConfig(criterion_code="KS"))
    spec = factory.resolve(
        "normal",
        CriterionConfig(
            criterion_code="KS",
            parameters={
                "parameters": {"mean": 0, "var": 1},
            },
        ),
    )
    assert json.loads(spec.parameters_json)["parameters"] == {"mean": 0.0, "var": 1.0}
    assert isinstance(factory.create(spec).execute_statistic(Sample(np.array([-1.0, 0.0, 1.0]))), float)


@pytest.mark.parametrize(
    "hypothesis,code,parameters",
    [
        ("unknown", "SW", {}),
        ("normal", "unknown", {}),
        ("normal", "SW", {"unknown": True}),
        ("normal", "SW", {"parameters": []}),
        ("normal", "SW", {"parameters": {"mean": True}}),
    ],
)
def test_invalid_descriptions_are_rejected(hypothesis: str, code: str, parameters: dict[str, JsonValue]) -> None:
    with pytest.raises(CriterionResolutionError):
        PysatlCriterionFactory().resolve(hypothesis, CriterionConfig(criterion_code=code, parameters=parameters))


def test_ambiguous_discovery_is_rejected() -> None:
    from pysatl_criterion import DistributionType
    from pysatl_criterion.utils.statistic import get_available_criteria

    cls = next(cls for cls in get_available_criteria(DistributionType("normal")) if cls.short_code() == "SW")
    with patch("pysatl_criterion.utils.statistic.get_available_criteria", return_value=[cls, cls]):
        with pytest.raises(CriterionResolutionError):
            PysatlCriterionFactory().resolve("normal", CriterionConfig(criterion_code="SW"))


def test_stale_and_tampered_specifications_are_rejected() -> None:
    factory = PysatlCriterionFactory()
    spec = factory.resolve("normal", CriterionConfig(criterion_code="RJ"))
    for changed in (
        replace(spec, backend="other"),
        replace(spec, implementation_revision="old"),
        replace(spec, implementation_id="other"),
        replace(spec, parameters_json="{}"),
    ):
        with pytest.raises(CriterionResolutionError):
            factory.create(changed)


@pytest.mark.parametrize("parameters", ["[]", "null", "{", '{"value":NaN}'])
def test_spec_rejects_invalid_parameters(parameters: str) -> None:
    with pytest.raises(ValueError):
        ResolvedCriterionSpec("backend", "normal", "SW", "implementation", "revision", parameters)


def test_enum_defaults_round_trip_as_json() -> None:
    factory = PysatlCriterionFactory()
    spec = factory.resolve(
        "normal",
        CriterionConfig(
            criterion_code="KS",
            parameters={
                "parameters": {"mean": 0.0, "var": 1.0},
            },
        ),
    )
    parameters = json.loads(spec.parameters_json)
    assert parameters["alternative_type"] == "two_tailed"
    assert factory.resolve("normal", CriterionConfig(criterion_code="KS", parameters=parameters)) == spec
    factory.create(spec)
