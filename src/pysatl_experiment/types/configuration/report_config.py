"""Resolved report definitions used by experiment services."""

from pathlib import Path
from typing import Literal

from pydantic import field_validator

from pysatl_experiment.types.configuration.config_model import ConfigModel


class ReportConfig(ConfigModel):
    """Store an absolute template path and an absolute output directory."""

    template_path: Path
    results_path: Path
    report_mode: Literal["with-chart", "without-chart"] = "with-chart"
    output_format: Literal["html", "pdf"] = "html"

    @field_validator("template_path", "results_path")
    @classmethod
    def absolute_paths(cls, value: Path) -> Path:
        """Require paths to have been resolved before entering the internal model."""
        if not value.is_absolute():
            raise ValueError("Internal report paths must be absolute")
        return value
