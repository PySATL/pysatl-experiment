"""Verify uniqueness after resolution of criterion defaults."""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.exception.criterion_resolution_error import CriterionResolutionError
from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
from pysatl_experiment.factory.criterion.pysatl_criterion_factory import PysatlCriterionFactory
from pysatl_experiment.service.criterion.criterion_set_resolver import CriterionSetResolver
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


def test_resolved_nested_parameters_and_nonadjacent_indices() -> None:
    implicit = CriterionConfig(criterion_code="KS", parameters={"parameters": {"mean": 0, "var": 1}})
    explicit = CriterionConfig(
        criterion_code="KS", parameters={"parameters": {"mean": 0.0, "var": 1.0}, "alternative_type": "two_tailed"}
    )
    resolver = CriterionSetResolver(PysatlCriterionFactory())
    with pytest.raises(CriterionResolutionError, match=r"control.*criteria\[0\].*criteria\[2\].*KS"):
        resolver.resolve("normal", [implicit, CriterionConfig(criterion_code="SW"), explicit], scenario_name="control")


def test_variants_keep_order_across_scenarios() -> None:
    factory = PysatlCriterionFactory()
    resolver = CriterionSetResolver(factory)
    criteria = [
        CriterionConfig(criterion_code="RJ", parameters={"weighted": True}),
        CriterionConfig(criterion_code="RJ"),
    ]
    expected = tuple(factory.resolve("normal", item) for item in criteria)
    for scenario in ("first", "second"):
        assert resolver.resolve("normal", criteria, scenario_name=scenario) == expected


def test_distinct_implementations_resolved_once_per_entry() -> None:
    factory = create_autospec(AbstractCriterionFactory, instance=True)
    base = ResolvedCriterionSpec("backend", "normal", "RJ", "impl", "1", "{}")
    specs = tuple(replace(base, implementation_id=str(i)) for i in range(256))
    factory.resolve.side_effect = specs
    criteria = [CriterionConfig(criterion_code="RJ", parameters={"implementation": i}) for i in range(len(specs))]
    assert CriterionSetResolver(factory).resolve("normal", criteria, scenario_name="normal") == specs
    assert factory.resolve.call_count == len(criteria)
