"""Resolve criterion defaults and enforce scenario-local uniqueness during planning."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from pysatl_experiment.exception.criterion_resolution_error import CriterionResolutionError
from pysatl_experiment.types.configuration.criterion_config import CriterionConfig
from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory


class CriterionSetResolver:
    """Preserve declaration order and reject repeated resolved identities."""

    def __init__(self, criteria: AbstractCriterionFactory) -> None:
        self._criteria = criteria

    def resolve(
        self, hypothesis: str, criteria: Sequence[CriterionConfig], *, scenario_name: str
    ) -> tuple[ResolvedCriterionSpec, ...]:
        """Resolve one scenario before expanding its criteria across sample sizes."""
        positions: dict[str, int] = {}
        resolved: list[ResolvedCriterionSpec] = []
        for index, criterion in enumerate(criteria):
            spec = self._criteria.resolve(hypothesis, criterion)
            key = spec.criterion_id
            if key in positions:
                raise CriterionResolutionError(
                    f"Scenario {scenario_name!r}: criteria[{positions[key]}] and criteria[{index}] "
                    f"resolve to the same criterion {spec.criterion_code!r} after applying defaults. "
                    "Remove one entry or change its parameters."
                )
            positions[key] = index
            resolved.append(spec)
        return tuple(resolved)
