"""Single source of truth for experiment creation defaults.

The values below are used when the ``create`` command writes a new experiment
configuration and when the validation models fill in a setting that a user
configuration leaves out. Keeping them in one immutable mapping stops the two
copies from drifting apart.
"""

from types import MappingProxyType
from typing import Final


DEFAULT_PARALLEL_WORKERS: Final[int] = 1
"""Worker count used when an experiment configuration does not set one."""

DEFAULT_EXPERIMENT_SETTINGS: Final[MappingProxyType[str, str | int]] = MappingProxyType(
    {
        "generator_type": "standard",
        "executor_type": "standard",
        "report_builder_type": "standard",
        "run_mode": "reuse",
        "report_mode": "with-chart",
        "parallel_workers": DEFAULT_PARALLEL_WORKERS,
    }
)
"""Defaults written into a newly created experiment configuration.

The mapping is read-only so a caller cannot change the defaults for other
callers. Use :func:`default_experiment_settings` when a mutable copy is needed.
"""


def default_experiment_settings() -> dict[str, str | int]:
    """
    Return a fresh mutable copy of the experiment creation defaults.

    Returns
    -------
    dict[str, str | int]
        A new dictionary holding the same values as
        :data:`DEFAULT_EXPERIMENT_SETTINGS`.
    """
    return dict(DEFAULT_EXPERIMENT_SETTINGS)
