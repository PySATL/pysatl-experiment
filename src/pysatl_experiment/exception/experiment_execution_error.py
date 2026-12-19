"""Failure of an identified experiment execution."""


class ExperimentExecutionError(RuntimeError):
    """Expose the execution identifier while preserving the original exception chain."""

    def __init__(self, execution_id: int, message: str) -> None:
        self.execution_id = execution_id
        super().__init__(f"Execution {execution_id} failed: {message}")
