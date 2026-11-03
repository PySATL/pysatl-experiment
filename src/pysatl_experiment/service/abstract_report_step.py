"""Report steps exposing successfully produced artifacts."""

from abc import abstractmethod
from pathlib import Path

from pysatl_experiment.service.abstract_experiment_step import AbstractExperimentStep


class AbstractReportStep(AbstractExperimentStep):
    """Expose report paths without coupling the executor to report implementations."""

    @property
    @abstractmethod
    def report_paths(self) -> tuple[Path, ...]:
        """Return successfully produced report paths for this step instance."""
