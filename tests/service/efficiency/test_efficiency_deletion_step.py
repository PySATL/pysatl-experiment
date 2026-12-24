"""Delete only the efficiency experiment named by the planned task."""

from collections.abc import Mapping

from typing_extensions import override

from pysatl_experiment.persistence.abstract_efficiency_result_dao import AbstractEfficiencyResultDAO
from pysatl_experiment.service.efficiency.efficiency_deletion_step import EfficiencyDeletionStep
from pysatl_experiment.types.efficiency.bahadur_estimate import BahadurEstimate
from pysatl_experiment.types.efficiency.efficiency_estimate import EfficiencyEstimate
from pysatl_experiment.types.planning.efficiency_deletion_task import EfficiencyDeletionTask


class _ScopedDAO(AbstractEfficiencyResultDAO):
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], EfficiencyEstimate | BahadurEstimate] = {}
        self.deleted: list[str] = []

    @override
    def read(self, experiment_name: str, result_id: str) -> EfficiencyEstimate | BahadurEstimate | None:
        return self.rows.get((experiment_name, result_id))

    @override
    def write_batch(
        self,
        experiment_name: str,
        source_execution_id: int,
        estimates: Mapping[str, EfficiencyEstimate | BahadurEstimate],
    ) -> None:
        for result_id, estimate in estimates.items():
            self.rows[(experiment_name, result_id)] = estimate

    @override
    def delete(self, experiment_name: str) -> None:
        self.deleted.append(experiment_name)
        self.rows = {key: value for key, value in self.rows.items() if key[0] != experiment_name}


def test_deletion_step_scopes_cleanup_to_task_experiment() -> None:
    dao = _ScopedDAO()
    estimate = EfficiencyEstimate(1.0, 0.1, (0.9, 1.1), ())
    foreign = EfficiencyEstimate(2.0, 0.2, (1.8, 2.2), ())
    dao.write_batch("efficiency", 1, {"own": estimate})
    dao.write_batch("other", 1, {"other": foreign})

    EfficiencyDeletionStep(dao).execute(EfficiencyDeletionTask("efficiency"))

    assert dao.deleted == ["efficiency"]
    assert dao.rows == {("other", "other"): foreign}
