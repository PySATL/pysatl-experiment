"""Dedicated spawn process with one outstanding input and streamed results."""

from __future__ import annotations

import os
import traceback
from collections.abc import Generator
from multiprocessing import get_context
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from threading import Lock
from typing import TYPE_CHECKING, cast

from typing_extensions import override

from pysatl_experiment.exception.measurement_error import MeasurementError
from pysatl_experiment.persistence.models.time_complexity_result import TimeComplexityResult
from pysatl_experiment.service.abstract_item_reader import AbstractItemReader
from pysatl_experiment.service.abstract_measurement_session import AbstractMeasurementSession
from pysatl_experiment.service.abstract_statistic_timer import AbstractStatisticTimer
from pysatl_experiment.service.measurement.statistic_measurement_processor import StatisticMeasurementProcessor
from pysatl_experiment.types.configuration.measurement_config import MeasurementConfig
from pysatl_experiment.types.measurement.statistic_measurement_work import StatisticMeasurementWork


if TYPE_CHECKING:
    from pysatl_experiment.factory.abstract_criterion_factory import AbstractCriterionFactory


_spawn_lock = Lock()
_THREAD_VARIABLES = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def _run_session(
    connection: Connection, factory: AbstractCriterionFactory, timer: AbstractStatisticTimer, config: MeasurementConfig
) -> None:
    try:
        processor = StatisticMeasurementProcessor(factory, timer, config)
        while (work := cast(StatisticMeasurementWork | None, connection.recv())) is not None:
            for result in processor.process(work):
                connection.send(result)
                if connection.recv() is not True:
                    raise MeasurementError("Invalid result acknowledgement")
            connection.send(None)
    except BaseException:
        try:
            connection.send(traceback.format_exc())
        except (OSError, EOFError):
            pass
    finally:
        connection.close()


class ProcessMeasurementSession(AbstractMeasurementSession):
    """Start a fresh process per invocation; keep all DAO operations in the parent.

    Standard numerical-library thread limits are inherited before spawn imports.
    Only one sample is in flight; every result waits for parent acknowledgement.
    Parent writes finish before the next repeat starts. Closing an
    unfinished iterator terminates the process, including a blocked calculation.
    Factories and timers must be picklable and must not own database resources.
    """

    def __init__(self, factory: AbstractCriterionFactory, timer: AbstractStatisticTimer) -> None:
        self._factory = factory
        self._timer = timer

    @override
    def iterate_results(
        self, reader: AbstractItemReader[StatisticMeasurementWork], measurement: MeasurementConfig
    ) -> Generator[TimeComplexityResult, None, None]:
        """Stream results from one independent process, propagating worker failures."""
        if measurement.concurrent_measurements != 1:
            raise ValueError("Concurrent measurements are not implemented; use concurrent_measurements=1")
        context = get_context("spawn")
        pipe = context.Pipe()
        parent: Connection = cast(Connection, pipe[0])
        child = pipe[1]
        process = context.Process(target=_run_session, args=(child, self._factory, self._timer, measurement))
        try:
            self._start(process, measurement.library_threads)
            child.close()
            while (work := reader.read()) is not None:
                parent.send(work)
                while True:
                    message = self._receive(parent, process)
                    if message is None:
                        break
                    if isinstance(message, str):
                        raise MeasurementError(f"Measurement process failed:\n{message}")
                    yield message
                    parent.send(True)
            parent.send(None)
            process.join(timeout=5)
            if process.is_alive() or process.exitcode != 0:
                raise MeasurementError("Measurement process did not exit normally")
        except (EOFError, OSError) as error:
            raise MeasurementError("Measurement process connection was lost") from error
        finally:
            parent.close()
            child.close()
            if process.pid is not None:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=5)
                if process.is_alive():
                    process.kill()
                    process.join()
                process.close()

    @staticmethod
    def _start(process: BaseProcess, library_threads: int) -> None:
        with _spawn_lock:
            previous = {name: os.environ.get(name) for name in _THREAD_VARIABLES}
            try:
                for name in _THREAD_VARIABLES:
                    os.environ[name] = str(library_threads)
                process.start()
            finally:
                for name, value in previous.items():
                    if value is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = value

    @staticmethod
    def _receive(connection: Connection, process: BaseProcess) -> TimeComplexityResult | str | None:
        while not connection.poll(0.1):
            if not process.is_alive():
                raise MeasurementError(f"Measurement process exited with code {process.exitcode}")
        return cast(TimeComplexityResult | str | None, connection.recv())
