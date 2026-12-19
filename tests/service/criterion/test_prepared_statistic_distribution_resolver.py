"""Prepared-source resolver checks checkpoint completeness without generating new samples."""

import subprocess
import sys
from dataclasses import replace
from unittest.mock import create_autospec

import numpy as np
import pytest
from pysatl_criterion.statistics.goodness_of_fit.goodness_of_fit_statistic import AbstractGoodnessOfFitStatistic

from pysatl_experiment.factory.batch.batch_runner_factory import BatchRunnerFactory
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models import (
    DataBatch,
    GeneratedSample,
    GeneratedSampleKey,
)
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.criterion import PreparedStatisticDistributionResolver


def query() -> GeneratedSampleQuery:
    return GeneratedSampleQuery(
        experiment_name="experiment", series_id="series", sample_size=8, sample_index_start=0, sample_index_stop=4
    )


def records() -> tuple[GeneratedSample, ...]:
    from pysatl_experiment.types.sample import Sample

    return tuple(
        GeneratedSample(
            GeneratedSampleKey("experiment", "series", 8, index), Sample(np.full(8, value, dtype=np.float64))
        )
        for index, value in enumerate([0.0, 0.0, 0.0, 10.0])
    )


def test_resolver_preserves_duplicate_values_and_reads_bounded_pages() -> None:
    statistics = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    values = records()
    statistics.read_batch.side_effect = [DataBatch(values[:2], "next"), DataBatch(values[2:])]
    resolver = PreparedStatisticDistributionResolver(statistics, query(), 2, 4, BatchRunnerFactory())
    criterion = create_autospec(AbstractGoodnessOfFitStatistic, instance=True)
    criterion.execute_statistic.side_effect = [0.0, 0.0, 0.0, 10.0]
    assert resolver.resolve(criterion, 8) == [0, 0, 0, 10]
    assert criterion.execute_statistic.call_count == 4
    assert statistics.read_batch.call_count == 2
    assert all(call.kwargs["limit"] == 2 for call in statistics.read_batch.call_args_list)


@pytest.mark.parametrize("case", ["gap", "duplicate", "foreign", "extra", "incomplete"])
def test_resolver_rejects_mismatched_or_incomplete_sources(case: str) -> None:
    statistics = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    values = list(records())
    if case == "gap":
        values.pop(1)
    elif case == "duplicate":
        values[1] = values[0]
    elif case == "foreign":
        item = values[0]
        values[0] = replace(item, key=replace(item.key, series_id="other"))
    elif case == "extra":
        values.append(values[-1])
    else:
        values.pop()
    statistics.read_batch.return_value = DataBatch(tuple(values))
    resolver = PreparedStatisticDistributionResolver(statistics, query(), 2, 4, BatchRunnerFactory())
    with pytest.raises(ValueError):
        resolver.resolve(create_autospec(AbstractGoodnessOfFitStatistic, instance=True), 8)


def test_source_limit_is_checked_before_reading_or_allocating() -> None:
    statistics = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    with pytest.raises(ValueError, match="source limits"):
        PreparedStatisticDistributionResolver(statistics, query(), 2, 3, BatchRunnerFactory())
    statistics.read_batch.assert_not_called()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_resolver_rejects_nonfinite_native_statistics(value: float) -> None:
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    samples.read_batch.return_value = DataBatch(records())
    statistic = create_autospec(AbstractGoodnessOfFitStatistic, instance=True)
    statistic.execute_statistic.return_value = value
    with pytest.raises(ValueError, match="finite"):
        PreparedStatisticDistributionResolver(samples, query(), 2, 4, BatchRunnerFactory()).resolve(statistic, 8)


def test_statistic_accumulation_does_not_report_durable_catalog_writes() -> None:
    from pysatl_experiment.service.progress import AbstractProgressObserver, AbstractProgressScope

    observer = create_autospec(AbstractProgressObserver, instance=True)
    scope = create_autospec(AbstractProgressScope, instance=True)
    observer.open.return_value.__enter__.return_value = scope
    samples = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    samples.read_batch.return_value = DataBatch(records())
    statistic = create_autospec(AbstractGoodnessOfFitStatistic, instance=True)
    statistic.execute_statistic.return_value = 1.0
    values = PreparedStatisticDistributionResolver(
        samples, query(), 2, 4, BatchRunnerFactory(), progress=observer
    ).resolve(statistic, 8)
    assert len(values) == len(records())
    assert scope.advance.call_count == len(values)
    scope.persisted.assert_not_called()


def test_import_before_factory_registration() -> None:
    """Check the public adapter import without a preloaded composition root."""
    subprocess.run(
        [sys.executable, "-c", "from pysatl_experiment.service.criterion import PreparedStatisticDistributionResolver"],
        check=True,
    )
