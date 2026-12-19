"""Error raised when a processor batch exceeds its failure tolerance."""


class TaskFailuresExceededError(RuntimeError):
    """Report excessive failures after all available tasks have been drained."""
