"""Reusable typed configuration-to-execution lifecycle."""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from traceback import format_exc
from typing import TYPE_CHECKING, Generic, TypeVar
from uuid import UUID, uuid4

from typing_extensions import override

from pysatl_experiment.exception.experiment_execution_error import ExperimentExecutionError
from pysatl_experiment.loggers.context import ExperimentContextAdapter
from pysatl_experiment.persistence.models.experiment_execution import ExperimentExecution
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.service.abstract_experiment_executor import AbstractExperimentExecutor
from pysatl_experiment.service.abstract_experiment_run_handler import AbstractExperimentRunHandler
from pysatl_experiment.service.abstract_report_step import AbstractReportStep
from pysatl_experiment.service.configuration.experiment_config_service import ExperimentConfigService
from pysatl_experiment.types.configuration.abstract_experiment_config import AbstractExperimentConfig
from pysatl_experiment.types.configuration.loaded_config import LoadedConfig
from pysatl_experiment.types.execution.experiment_run_result import ExperimentRunResult
from pysatl_experiment.types.step_status import StepStatus
from pysatl_experiment.utils.storage_connection import public_error, public_snapshot


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_experiment_runtime_factory import AbstractExperimentRuntimeFactory


ConfigT = TypeVar("ConfigT", bound=AbstractExperimentConfig)


class ConfiguredExperimentRunner(AbstractExperimentRunHandler, Generic[ConfigT]):
    """Share lifecycle orchestration across independently registered experiment kinds."""

    def __init__(
        self,
        parser: AbstractConfigParser[ConfigT],
        runtime: AbstractExperimentRuntimeFactory[ConfigT],
        executor: AbstractExperimentExecutor,
        *,
        registration_scope: Callable[[ConfigT, Path], AbstractContextManager[UUID | None]] | None = None,
        configuration: ExperimentConfigService[ConfigT] | None = None,
    ) -> None:
        self._configuration = configuration if configuration is not None else ExperimentConfigService(parser)
        self._runtime = runtime
        self._executor = executor
        self._registration_scope = registration_scope

    @override
    def run(self, loaded: LoadedConfig) -> ExperimentRunResult:
        """Return successful artifacts; propagate failures after releasing the runtime."""
        config = self._configuration.parse(loaded)
        registration = (
            self._registration_scope(config, loaded.source_path)
            if self._registration_scope is not None
            else nullcontext()
        )
        with registration as scope_id, self._runtime.open_history(config) as history:
            snapshot = config.model_dump_json()
            execution = ExperimentExecution(
                execution_id=uuid4().int,
                experiment_name=config.experiment_name,
                experiment_type=config.experiment_type,
                source_path=loaded.source_path,
                configuration_json=public_snapshot(snapshot),
                started_at=datetime.now(timezone.utc),
            )
            if scope_id is None:
                history.start(execution)
            else:
                history.start(execution, scope_id=scope_id)
            log = ExperimentContextAdapter(
                logging.getLogger(__name__),
                {
                    "experiment_name": execution.experiment_name,
                    "experiment_type": execution.experiment_type,
                    "execution_id": execution.execution_id,
                },
            )
            failed_steps: list[str] = []
            pending: list[tuple[int, str]] = []

            def record_step(position: int, step_id: str, status: StepStatus, total: int, failed: int) -> None:
                if status is StepStatus.FAILED:
                    failed_steps.append(step_id)
                log.info(
                    "Step status changed",
                    extra={
                        "step": step_id,
                        "position": position,
                        "status": status.value,
                        "tasks_total": total,
                        "tasks_failed": failed,
                    },
                )
                if status is StepStatus.PENDING:
                    pending.append((position, step_id))
                    if len(pending) == 500 or position + 1 == len(plan.items):
                        history.record_pending(execution, tuple(pending))
                        pending.clear()
                    return
                try:
                    history.record_step(execution, position, step_id, status, total, failed)
                except Exception:
                    if status is not StepStatus.FAILED:
                        raise
                    log.exception("Could not persist failed step", extra={"step": step_id})

            log.info("Experiment run started")
            try:
                with self._runtime.open(config) as factory:
                    planner = factory.create_planner(config)
                    steps = factory.create_steps(config, execution_id=execution.execution_id)
                    with planner.plan(config) as plan:
                        self._executor.execute(replace(plan, on_step=record_step), steps)
                    reports = tuple(
                        dict.fromkeys(
                            path
                            for step in steps.values()
                            if isinstance(step, AbstractReportStep)
                            for path in step.report_paths
                        )
                    )
            except BaseException as error:
                details = public_error(format_exc(), snapshot)
                log.error(
                    "Experiment run failed: %s",
                    details,
                    extra={"failed_steps": failed_steps},
                )
                failed = replace(
                    execution,
                    status="failed",
                    finished_at=datetime.now(timezone.utc),
                    error=details,
                )
                try:
                    history.finish(failed)
                except Exception as history_error:
                    raise ExperimentExecutionError(
                        execution.execution_id,
                        public_error(f"{error}; could not persist failure: {history_error}", snapshot),
                    ) from error
                if isinstance(error, Exception):
                    raise ExperimentExecutionError(
                        execution.execution_id, public_error(str(error), snapshot)
                    ) from error
                raise
            try:
                history.finish(
                    replace(execution, status="succeeded", finished_at=datetime.now(timezone.utc), report_paths=reports)
                )
            except Exception as error:
                raise ExperimentExecutionError(
                    execution.execution_id, public_error(f"Could not persist success: {error}", snapshot)
                ) from error
            log.info("Experiment run finished")
        return ExperimentRunResult(execution_id=execution.execution_id, status="succeeded", report_paths=reports)
