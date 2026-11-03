"""Execution-scoped filenames for report artifacts."""

import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from pysatl_experiment.types.configuration.report_config import ReportConfig


class ReportArtifactPathResolver:
    """Keep report paths distinct across executions, templates, modes, and formats.

    Direct component users may omit the identifier to allocate a standalone
    artifact scope. Lifecycle runners supply the identifier stored in history.
    Filenames contain one 20-character digest instead of the raw execution ID
    and template name; history retains the complete execution-to-path mapping.
    """

    def __init__(self, execution_id: int | None = None) -> None:
        if execution_id is not None and (isinstance(execution_id, bool) or execution_id <= 0):
            raise ValueError("execution_id must be a positive integer")
        self._execution_id = execution_id if execution_id is not None else uuid4().int

    def resolve(self, experiment_name: str, report: ReportConfig) -> Path:
        """Return an artifact path without creating directories or files."""
        slug = re.sub(r"[^\w.-]+", "_", experiment_name)[:80]
        identity = json.dumps(
            [self._execution_id, experiment_name, str(report.template_path), report.report_mode],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        suffix = hashlib.sha256(identity.encode()).hexdigest()[:20]
        return report.results_path / f"{slug}-{suffix}.{report.output_format}"
