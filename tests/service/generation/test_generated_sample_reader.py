"""Verify bounded, ordered reads against a detached DAO double."""

from dataclasses import replace
from unittest.mock import call, create_autospec

import numpy as np
import pytest
from typing_extensions import assert_type

from pysatl_experiment.exception import SampleIntervalError
from pysatl_experiment.persistence import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models import DataBatch, GeneratedSample, GeneratedSampleKey, LabelledSample
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.service.generation import GeneratedSampleReader
from pysatl_experiment.service.statistics import GeneratedSampleReader as StatisticsReader
from pysatl_experiment.types import Sample


QUERY = GeneratedSampleQuery(
    experiment_name="run", series_id="series", sample_size=2, sample_index_start=5, sample_index_stop=7
)


def _sample(index: int) -> LabelledSample:
    key = GeneratedSampleKey("run", "series", 2, index)
    return LabelledSample(key, Sample(np.array([1.0, 2.0])), "normal", (("mean", 1.0),), index)


def test_labelled_reader_shares_lazy_position_with_iterator() -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    first, second = _sample(5), _sample(6)
    dao.read_labelled_batch.side_effect = [DataBatch((first,), "next"), DataBatch((second,))]
    reader = GeneratedSampleReader(dao, QUERY, 3, labelled=True)
    dao.read_labelled_batch.assert_not_called()
    assert assert_type(reader.read(), LabelledSample | None) is first
    dao.read_labelled_batch.assert_called_once_with(QUERY, cursor=None, limit=3)
    assert list(reader) == [second]
    assert reader.read() is None
    assert dao.read_labelled_batch.call_args_list == [
        call(QUERY, cursor=None, limit=3),
        call(QUERY, cursor="next", limit=3),
    ]
    dao.read_batch.assert_not_called()


def test_original_import_uses_plain_read_and_accepts_empty_terminal_page() -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    rows = tuple(GeneratedSample(item.key, item.sample) for item in (_sample(5), _sample(6)))
    dao.read_batch.side_effect = [DataBatch(rows, "last"), DataBatch(())]
    assert StatisticsReader is GeneratedSampleReader
    reader = StatisticsReader(dao, QUERY, 2)
    assert assert_type(reader.read(), GeneratedSample | None) is rows[0]
    assert list(reader) == [rows[1]]
    dao.read_labelled_batch.assert_not_called()


@pytest.mark.parametrize("case", ["experiment", "series", "size", "duplicate", "gap", "extra", "truncated"])
def test_labelled_reader_rejects_invalid_page_before_yielding(case: str) -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    first, second = _sample(5), _sample(6)
    invalid = {
        "experiment": (first, replace(second, key=replace(second.key, experiment_name="other"))),
        "series": (first, replace(second, key=replace(second.key, series_id="other"))),
        "size": (first, replace(second, key=replace(second.key, sample_size=1), sample=Sample(np.ones(1)))),
        "duplicate": (first, first),
        "gap": (first, _sample(7)),
        "extra": (first, second, _sample(7)),
        "truncated": (first,),
    }
    dao.read_labelled_batch.return_value = DataBatch(invalid[case])
    with pytest.raises(SampleIntervalError, match="Incomplete series"):
        GeneratedSampleReader(dao, QUERY, 3, labelled=True).read()


def test_empty_interval_and_invalid_requests_do_not_access_storage() -> None:
    dao = create_autospec(AbstractGeneratedSampleDAO, instance=True)
    assert list(GeneratedSampleReader(dao, replace(QUERY, sample_index_stop=5), 1)) == []
    for limit in (True, 0, -1):
        with pytest.raises(ValueError, match="limit"):
            GeneratedSampleReader(dao, QUERY, limit)
    for query in (replace(QUERY, series_id=None), replace(QUERY, sample_index_stop=None)):
        with pytest.raises(ValueError):
            GeneratedSampleReader(dao, query, 1)
    dao.read_batch.assert_not_called()
