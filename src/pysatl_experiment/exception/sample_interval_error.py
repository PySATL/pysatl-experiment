"""Errors in the sequence of stored observations."""


class SampleIntervalError(ValueError):
    """A sample interval is incomplete, out of order or contains unexpected keys."""
