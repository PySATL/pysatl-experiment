"""Tests for execution assembly contracts during migration."""

import inspect
from pathlib import Path

import pytest

from pysatl_experiment.factory import AbstractExperimentFactory, TimeComplexityExperimentFactory
from pysatl_experiment.service import AbstractExperimentPlanner, AbstractExperimentStep
from pysatl_experiment.service.configuration import ExperimentConfigService


@pytest.mark.parametrize("contract", [AbstractExperimentFactory, AbstractExperimentPlanner, AbstractExperimentStep])
def test_execution_contracts_remain_abstract(contract: type) -> None:
    assert inspect.isabstract(contract)
    with pytest.raises(TypeError):
        contract()


def test_unmigrated_assembly_fails_explicitly() -> None:
    factory = TimeComplexityExperimentFactory()
    source = (
        Path(__file__).resolve().parents[2] / "experiment_example/configs/time_complexity/normal_time_complexity.yaml"
    )
    config = ExperimentConfigService(factory.create_config_parser()).load(source)
    with pytest.raises(NotImplementedError, match="planner assembly"):
        factory.create_planner(config)
    with pytest.raises(NotImplementedError, match="step assembly"):
        factory.create_steps(config)
