"""Check stored series identities independently of installed generator versions."""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from pysatl_experiment.exception import GeneratorResolutionError
from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.service.generation import LabelledSeriesResolver
from pysatl_experiment.service.planning.generation_only_experiment_planner import GenerationOnlyExperimentPlanner
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.generation import ResolvedGeneratorSpec, ResolvedLabelledSeries


SPEC = ResolvedGeneratorSpec("test", "normal", "generator", "rev1", (("mean", 0.0), ("var", 1.0)))
RULES = {
    "var": {"type": "random_uniform", "low": 1, "high": 4},
    "mean": {"type": "random_uniform", "low": 0, "high": 3},
}


def _config(**params: object) -> GenerationOnlyExperimentConfig:
    return GenerationOnlyExperimentConfig.model_validate(
        {
            "experiment_name": "training",
            "storage_connection": "sqlite://",
            "run_mode": "reuse",
            "generate": {"seed": 42, "samples_count": 3, "sample_sizes": [8]},
            "distribution": {"distribution_type": "normal", "distribution_params": params},
        }
    )


def test_fixed_series_preserves_defaults_and_storage_identity() -> None:
    generators = create_autospec(AbstractSampleGeneratorFactory, instance=True)
    generators.resolve.return_value = SPEC
    resolver = LabelledSeriesResolver(generators)
    config = _config()
    fixed = resolver.resolve(config)
    assert fixed == ResolvedLabelledSeries(
        "labelled-v1:fd225e20593a8b008a081c24fd290cd147257b05d99542d79ad1e78c8a4a9d3d", SPEC, ()
    )
    generators.resolve.assert_called_once()
    assert resolver.resolve(_config(mean=0, var=1)) == fixed
    settings = config.generate.model_copy(update={"samples_count": 12, "sample_sizes": [16], "write_batch_size": 2})
    assert resolver.resolve(config.model_copy(update={"generate": settings})) == fixed
    settings = settings.model_copy(update={"seed": 43})
    assert resolver.resolve(config.model_copy(update={"generate": settings})).series_id != fixed.series_id
    generators.resolve.return_value = replace(SPEC, implementation_revision="rev2")
    assert resolver.resolve(config).series_id != fixed.series_id
    generators.create.assert_not_called()


def test_uniform_series_preserves_identity_and_validates_sorted_bounds() -> None:
    generators = create_autospec(AbstractSampleGeneratorFactory, instance=True)
    generators.resolve.return_value = SPEC
    resolver = LabelledSeriesResolver(generators)
    series = resolver.resolve(_config(**RULES))
    assert series == ResolvedLabelledSeries(
        "labelled-v2:05e3d230c8c443895cfe32204a1cba0c5d9e4d00418594d1dc5229c824b45962",
        SPEC,
        (("mean", 0.0, 3.0), ("var", 1.0, 4.0)),
    )
    assert [call.args[0].distribution_params for call in generators.resolve.call_args_list] == [
        {"mean": 0, "var": 1},
        {"mean": 3, "var": 4},
    ]
    assert resolver.resolve(_config(**dict(reversed(RULES.items())))) == series
    changed = _config(mean=RULES["mean"], var={**RULES["var"], "high": 5})
    assert resolver.resolve(changed).series_id != series.series_id


def test_invalid_upper_bound_prevents_overwrite_plan() -> None:
    generators = create_autospec(AbstractSampleGeneratorFactory, instance=True)
    generators.resolve.side_effect = [SPEC, GeneratorResolutionError("Invalid upper bound")]
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    planner = GenerationOnlyExperimentPlanner(dao, LabelledSeriesResolver(generators))
    with pytest.raises(GeneratorResolutionError, match="upper bound"):
        planner.plan(_config(**RULES).model_copy(update={"run_mode": "overwrite"}))
    assert not dao.mock_calls
