"""Check resolved parameter comparisons and fallback identifiers."""

from pysatl_experiment.service.reporting.criterion_label_resolver import CriterionLabelResolver
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


def test_unique_criterion_keeps_code() -> None:
    assert CriterionLabelResolver().resolve("SW", {"a": '{"mean":1}'}) == {"a": "SW"}


def test_nested_differences_are_stable_and_common_fields_are_omitted() -> None:
    variants = {
        "a": '{"parameters":{"var":1,"mean":0.0},"weighted":true}',
        "b": '{"weighted":false,"parameters":{"mean":1.0,"var":1}}',
    }
    expected = {
        "a": "normal / KS (parameters.mean=0.0, weighted=true)",
        "b": "normal / KS (parameters.mean=1.0, weighted=false)",
    }
    resolver = CriterionLabelResolver()
    assert resolver.resolve("normal / KS", variants) == expected
    assert resolver.resolve("normal / KS", dict(reversed(variants.items()))) == expected


def test_fallback_expands_colliding_id_suffixes_only_for_ambiguous_variants() -> None:
    variants = {
        "a12345678": '{"weighted":false}',
        "b12345678": '{"weighted":false}',
        "c12345678": '{"weighted":true}',
    }
    assert CriterionLabelResolver().resolve("RJ", variants) == {
        "a12345678": "RJ (weighted=false) [a12345678]",
        "b12345678": "RJ (weighted=false) [b12345678]",
        "c12345678": "RJ (weighted=true)",
    }


def test_identical_parameters_use_short_ids() -> None:
    assert CriterionLabelResolver().resolve("SW", {"id-12345678": "{}", "id-87654321": "{}"}) == {
        "id-12345678": "SW [12345678]",
        "id-87654321": "SW [87654321]",
    }


def test_resolve_many_groups_once_by_code_and_deduplicates_ids() -> None:
    first = ResolvedCriterionSpec("lib", "normal", "KS", "a", "1", '{"parameters":{"mean":0}}')
    second = ResolvedCriterionSpec("lib", "normal", "KS", "b", "1", '{"parameters":{"mean":1}}')
    third = ResolvedCriterionSpec("lib", "normal", "SW", "c", "1", "{}")
    fourth = ResolvedCriterionSpec("lib", "normal", "SW", "d", "1", "{}")
    resolver = CriterionLabelResolver()
    specs = (first, third, second, fourth, first)
    expected = {
        first.criterion_id: "KS (parameters.mean=0)",
        second.criterion_id: "KS (parameters.mean=1)",
        third.criterion_id: f"SW [{third.criterion_id[-8:]}]",
        fourth.criterion_id: f"SW [{fourth.criterion_id[-8:]}]",
    }
    assert resolver.resolve_many(iter(specs)) == expected
    assert resolver.resolve_many(reversed(specs)) == expected
    assert resolver.resolve_many([third, third]) == {third.criterion_id: "SW"}
