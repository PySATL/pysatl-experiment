"""Tests for publicly available abstract data access contracts."""

import inspect

import pytest

from pysatl_experiment.persistence import AbstractGeneratedSampleDAO, AbstractTimeComplexityResultDAO


@pytest.mark.parametrize("contract", [AbstractGeneratedSampleDAO, AbstractTimeComplexityResultDAO])
def test_dao_contracts_cannot_be_instantiated(contract: type) -> None:
    assert inspect.isabstract(contract)
    with pytest.raises(TypeError):
        contract()
