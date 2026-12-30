"""Plan independently reusable raw p-values followed by one fit per criterion."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from pysatl_experiment.service.abstract_calibration_identity_resolver import AbstractCalibrationIdentityResolver
from pysatl_experiment.service.criterion.criterion_set_resolver import CriterionSetResolver
from pysatl_experiment.service.generation.indexed_sample_generator import IndexedSampleGenerator
from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.p_value_task import PValueTask


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory
    from pysatl_experiment.factory.abstract_sample_generator_factory import AbstractSampleGeneratorFactory


def _identity(*fields: object) -> str:
    payload = json.dumps(fields, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


class BahadurExperimentPlanner:
    """Resolve actual generator and criterion settings before scheduling any mutation."""

    def __init__(
        self,
        generators: AbstractSampleGeneratorFactory,
        criteria: AbstractCriterionFactory,
        calibrations: AbstractCalibrationIdentityResolver,
    ) -> None:
        self._generators = generators
        self._criteria = CriterionSetResolver(criteria)
        self._calibrations = calibrations

    def tasks(self, config: EfficiencyExperimentConfig) -> tuple[BahadurTask, ...]:
        """Include inputs and backend revisions in keys, excluding presentation settings."""
        scenario = config.scenario
        if isinstance(scenario, str):
            raise ValueError("Bahadur requires an explicit scenario")
        null = self._generators.resolve(scenario.hypothesis)
        alternative = self._generators.resolve(scenario.distribution)
        series = IndexedSampleGenerator.series_id_for(null, config.seed, purpose=IndexedSampleGenerator.BAHADUR_NULL)
        results = []
        resolved = self._criteria.resolve(null.distribution_type, scenario.criteria, scenario_name=scenario.name)
        for spec in resolved:
            points = []
            for n in config.sample_sizes:
                tail = self._calibrations.resolve(spec, null, n).alternative
                key = _identity(
                    "quantile-v3", series, asdict(alternative), spec.criterion_id, n, config.samples_count, tail
                )
                points.append(
                    PValueTask(
                        config.experiment_name, key, spec, null, alternative, n, config.samples_count, config.seed, tail
                    )
                )
            result = _identity("bahadur-bic-v2", config.method, [p.point_id for p in points])
            results.append(BahadurTask(config.experiment_name, result, scenario.name, tuple(points)))
        return tuple(results)
