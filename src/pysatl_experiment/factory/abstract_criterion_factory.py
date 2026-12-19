"""Replaceable resolution and construction of criterion implementations."""

from abc import ABC, abstractmethod

from pysatl_experiment.service.abstract_criterion import AbstractCriterion
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


class AbstractCriterionFactory(ABC):
    """Resolve constructor defaults without calculating statistics."""

    @abstractmethod
    def resolve(self, hypothesis: str, config: CriterionConfig) -> ResolvedCriterionSpec:
        """Resolve the implementation and effective constructor arguments."""

    @abstractmethod
    def create(self, spec: ResolvedCriterionSpec) -> AbstractCriterion:
        """Create a fresh instance after checking specification compatibility."""
