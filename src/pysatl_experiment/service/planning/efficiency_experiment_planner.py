"""Plan efficiency estimates from power curves or Monte Carlo counts."""

import hashlib
import json

from typing_extensions import override

from pysatl_experiment.service.abstract_experiment_planner import AbstractExperimentPlanner
from pysatl_experiment.service.efficiency.power_curve_reader import PowerCurveReader
from pysatl_experiment.service.planning.bahadur_experiment_planner import BahadurExperimentPlanner
from pysatl_experiment.service.power.power_series_resolver import PowerSeriesResolver
from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig
from pysatl_experiment.types.configuration.power_experiment_config import PowerExperimentConfig
from pysatl_experiment.types.efficiency.efficiency_curve import EfficiencyCurve
from pysatl_experiment.types.planning.bahadur_task import BahadurTask
from pysatl_experiment.types.planning.efficiency_deletion_task import EfficiencyDeletionTask
from pysatl_experiment.types.planning.efficiency_report_task import EfficiencyReportTask
from pysatl_experiment.types.planning.efficiency_task import EfficiencyTask
from pysatl_experiment.types.planning.experiment_plan import ExperimentPlan
from pysatl_experiment.types.planning.experiment_plan_item import ExperimentPlanItem
from pysatl_experiment.types.power.power_series import PowerSeries


class EfficiencyExperimentPlanner(AbstractExperimentPlanner[EfficiencyExperimentConfig]):
    """Resolve the data source and estimation tasks for the requested measure."""

    def __init__(
        self, source: PowerCurveReader, series: PowerSeriesResolver, bahadur: BahadurExperimentPlanner
    ) -> None:
        self._bahadur = bahadur
        self._source, self._series = source, series

    @override
    def plan(self, config: EfficiencyExperimentConfig) -> ExperimentPlan:
        """Validate source selectors before scheduling any mutation."""
        estimates: tuple[EfficiencyTask | BahadurTask, ...]
        items: list[ExperimentPlanItem] = []
        if config.run_mode == "overwrite":
            items.append(ExperimentPlanItem("delete", EfficiencyDeletionTask(config.experiment_name)))
        if config.measure == "bahadur":
            fits = self._bahadur.tasks(config)
            for fit in fits:
                items.extend(ExperimentPlanItem("calculate_p_value", point) for point in fit.points)
                items.append(ExperimentPlanItem("calculate_bahadur", fit))
            estimates = fits
        else:
            estimates = self._power_tasks(config)
            items.extend(ExperimentPlanItem("calculate_efficiency", task) for task in estimates)
        items.extend(
            ExperimentPlanItem("report", EfficiencyReportTask(config.experiment_name, report, tuple(estimates)))
            for report in config.reports
        )
        return ExperimentPlan(tuple(items))

    def _power_tasks(self, config: EfficiencyExperimentConfig) -> tuple[EfficiencyTask, ...]:
        if config.power_experiment is None or config.significance_levels is None:
            raise ValueError("Missing source power experiment or significance levels")
        execution = self._source.source(config.power_experiment)
        power = PowerExperimentConfig.model_validate_json(execution.configuration_json)
        selected = [scenario for scenario in power.scenarios if scenario.name == config.scenario]
        if not selected:
            raise ValueError(f"Source power execution has no scenario {config.scenario!r}")
        if missing := set(config.significance_levels).difference(power.execute.significance_levels):
            raise ValueError(f"Requested significance levels are absent from source power: {sorted(missing)}")

        power = power.model_copy(update={"scenarios": selected})
        groups: dict[str, dict[int, PowerSeries]] = {}
        for series in self._series.resolve(power, self._series.generators(power)):
            groups.setdefault(series.criterion_spec.criterion_id, {})[series.calibration.sample_size] = series

        estimates = []
        for criterion_id, group in groups.items():
            ordered_series = tuple(group[size] for size in sorted(group))
            for alpha in config.significance_levels:
                selector = (
                    "efficiency-v1",
                    execution.execution_id,
                    config.scenario,
                    criterion_id,
                    str(alpha.normalize()),
                    config.measure,
                    config.method,
                    config.min_power,
                )
                result_id = hashlib.sha256(json.dumps(selector).encode()).hexdigest()
                curve = EfficiencyCurve(result_id, execution.execution_id, alpha, ordered_series)
                self._source.read(curve)
                scenario = selected[0]
                estimates.append(
                    EfficiencyTask(
                        config.experiment_name,
                        curve,
                        (config.measure, config.method),
                        config.min_power,
                        scenario.hypothesis,
                        scenario.distribution,
                    )
                )

        return tuple(estimates)
