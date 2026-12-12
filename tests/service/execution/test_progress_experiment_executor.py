"""Progress preserves executor validation, ordering, and failure behavior."""

from io import StringIO
from unittest.mock import create_autospec

import pytest
from rich.console import Console

from pysatl_experiment.service import AbstractExperimentStep
from pysatl_experiment.service.execution import ProgressExperimentExecutor, SequentialExperimentExecutor
from pysatl_experiment.service.progress import RichProgressObserver
from pysatl_experiment.types.planning import ExperimentPlan, ExperimentPlanItem, ExperimentTask


def test_progress_shows_completed_tasks_and_current_step() -> None:
    output = StringIO()
    step = create_autospec(AbstractExperimentStep, instance=True)
    first, second = ExperimentTask(), ExperimentTask()
    executor = ProgressExperimentExecutor(
        SequentialExperimentExecutor(),
        observer=RichProgressObserver(console=Console(file=output, width=150, color_system=None)),
    )
    executor.execute(
        ExperimentPlan((ExperimentPlanItem("compute", first), ExperimentPlanItem("compute", second))), {"compute": step}
    )
    assert [call.args[0] for call in step.execute.call_args_list] == [first, second]
    rendered = output.getvalue()
    assert "Experiment" in rendered and "compute" in rendered
    assert "2/2 tasks" in rendered
    assert "Done" in rendered


def test_failed_step_does_not_advance_or_run_later_work() -> None:
    output = StringIO()
    first = create_autospec(AbstractExperimentStep, instance=True)
    failed = create_autospec(AbstractExperimentStep, instance=True)
    failed.execute.side_effect = RuntimeError("calculation failed")
    later = create_autospec(AbstractExperimentStep, instance=True)
    plan = ExperimentPlan(tuple(ExperimentPlanItem(key, ExperimentTask()) for key in ("first", "failed", "later")))
    with pytest.raises(RuntimeError, match="calculation failed"):
        ProgressExperimentExecutor(
            SequentialExperimentExecutor(), observer=RichProgressObserver(console=Console(file=output, width=150))
        ).execute(
            plan,
            {"first": first, "failed": failed, "later": later},
        )
    later.execute.assert_not_called()
    assert "1/3 tasks" in output.getvalue()
    assert "Failed" in output.getvalue()


def test_preflight_validation_still_precedes_execution() -> None:
    step = create_autospec(AbstractExperimentStep, instance=True)
    plan = ExperimentPlan(
        (ExperimentPlanItem("known", ExperimentTask()), ExperimentPlanItem("unknown", ExperimentTask()))
    )
    with pytest.raises(ValueError, match="Unregistered"):
        ProgressExperimentExecutor(
            SequentialExperimentExecutor(), observer=RichProgressObserver(console=Console(file=StringIO()))
        ).execute(plan, {"known": step})
    step.execute.assert_not_called()


def test_empty_plan_displays_no_work() -> None:
    output = StringIO()
    ProgressExperimentExecutor(
        SequentialExperimentExecutor(), observer=RichProgressObserver(console=Console(file=output, width=150))
    ).execute(ExperimentPlan(), {})
    assert "No work" in output.getvalue()
