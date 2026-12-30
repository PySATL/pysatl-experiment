"""Check labelled dataset selection without a database or generator backend."""

from unittest.mock import call, create_autospec

import numpy as np
import pytest

from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models import DataBatch, GeneratedSampleKey, LabelledSample
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service import AbstractLabelledSeriesResolver
from pysatl_experiment.service.generation import LabelledSampleReadService
from pysatl_experiment.types import Sample
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig
from pysatl_experiment.types.generation import ResolvedGeneratorSpec, ResolvedLabelledSeries


@pytest.fixture
def config() -> GenerationOnlyExperimentConfig:
    return GenerationOnlyExperimentConfig.model_validate(
        {
            "experiment_name": "training",
            "storage_connection": "sqlite://",
            "run_mode": "overwrite",
            "generate": {"seed": 42, "samples_count": 2, "sample_sizes": [3, 1]},
            "distribution": {"distribution_type": "normal"},
        }
    )


def _row(size: int, index: int) -> LabelledSample:
    key = GeneratedSampleKey("training", "current", size, index)
    return LabelledSample(key, Sample(np.ones(size)), "normal", (("mean", 1.0),), index)


@pytest.mark.parametrize("size", [None, 1])
def test_reads_configured_sizes_lazily(config: GenerationOnlyExperimentConfig, size: int | None) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    resolver = create_autospec(AbstractLabelledSeriesResolver, instance=True)
    spec = ResolvedGeneratorSpec("test", "normal", "test", "v1", (("mean", 1.0),))
    resolver.resolve.return_value = ResolvedLabelledSeries("current", spec, ())
    sizes = [3, 1] if size is None else [1]
    expected = [_row(n, i) for n in sizes for i in range(2)]
    samples.read_labelled_batch.side_effect = [
        DataBatch((row,), "more" if row.key.sample_index == 0 else None) for row in expected
    ]
    rows = LabelledSampleReadService(samples, resolver).iter_samples(config, sample_size=size, batch_size=1)
    resolver.resolve.assert_not_called()
    assert not samples.mock_calls
    assert next(rows) is expected[0]
    assert samples.read_labelled_batch.call_count == 1
    assert list(rows) == expected[1:]
    resolver.resolve.assert_called_once_with(config)
    queries = [
        GeneratedSampleQuery(
            experiment_name="training",
            series_id="current",
            sample_size=n,
            sample_index_start=0,
            sample_index_stop=2,
            labelled_only=True,
        )
        for n in sizes
    ]
    assert samples.mock_calls == [
        call.read_labelled_batch(query, cursor=cursor, limit=1) for query in queries for cursor in (None, "more")
    ]


@pytest.mark.parametrize(("size", "limit"), [(True, 1), (2, 1), (None, True), (None, 0), (None, -1)])
def test_invalid_filters_fail_before_resolution_or_reads(
    config: GenerationOnlyExperimentConfig, size: int | None, limit: int
) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    resolver = create_autospec(AbstractLabelledSeriesResolver, instance=True)
    service = LabelledSampleReadService(samples, resolver)
    with pytest.raises(ValueError, match="sample_size" if size is not None else "batch_size"):
        next(service.iter_samples(config, sample_size=size, batch_size=limit))
    resolver.resolve.assert_not_called()
    assert not samples.mock_calls
