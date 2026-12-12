"""History commits, state transitions, paging, and storage of large UUID integers."""

import os
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pysatl_experiment.factory.runtime import SQLAlchemyExecutionHistoryFactory
from pysatl_experiment.persistence.models import ExperimentExecution
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentExecutionDAO, SQLAlchemySessionManager


def test_history_survives_resource_disposal_and_pages_only_one_experiment(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'history.sqlite'}"
    now = datetime.now(timezone.utc)
    first = ExperimentExecution(2**128 - 1, "target", "extension", tmp_path / "config.json", "{}", now)
    with SQLAlchemyExecutionHistoryFactory().open(url) as dao:
        dao.start(first)
        dao.start(replace(first, execution_id=1))
        dao.start(replace(first, execution_id=2, experiment_name="other"))
    sessions = SQLAlchemySessionManager(url)
    try:
        dao = SQLAlchemyExperimentExecutionDAO(sessions)
        assert dao.read(first.execution_id) == first
        page = dao.read_batch("target", limit=1)
        assert len(page.items) == 1 and page.items[0].execution_id == 1
        assert page.next_cursor is not None
        last = dao.read_batch("target", cursor=page.next_cursor, limit=1)
        assert last.items == (first,) and last.next_cursor is None
        with pytest.raises(ValueError, match="cursor"):
            dao.read_batch("other", cursor=page.next_cursor)
        with pytest.raises(ValueError, match="cursor"):
            dao.read_batch("target", cursor="invalid")
        complete = replace(first, status="succeeded", finished_at=now, report_paths=(tmp_path / "report.pdf",))
        dao.finish(complete)
        assert dao.read(first.execution_id) == complete
        with pytest.raises(ValueError, match="already finished"):
            dao.finish(complete)
        with pytest.raises(ValueError, match="not started"):
            dao.finish(replace(complete, execution_id=99))
        with pytest.raises(ValueError, match="original inputs changed"):
            dao.finish(replace(complete, execution_id=1, configuration_json='{"changed":true}'))
        assert dao.read(1) == replace(first, execution_id=1)
    finally:
        sessions.close()


def test_abrupt_process_exit_leaves_a_committed_running_attempt(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[3]
    script = """
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from pysatl_experiment.factory.runtime import SQLAlchemyExecutionHistoryFactory
from pysatl_experiment.persistence.models import ExperimentExecution
directory = Path(sys.argv[1])
with SQLAlchemyExecutionHistoryFactory().open(f"sqlite:///{directory / 'crash.sqlite'}") as dao:
    execution = ExperimentExecution(
        555, "crashed", "extension", directory / "config.json", "{}", datetime.now(timezone.utc)
    )
    dao.start(execution)
    os._exit(7)
"""
    completed = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=15,
        env=dict(os.environ, PYTHONPATH=str(project / "src")),
    )
    assert completed.returncode == 7, completed.stderr
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'crash.sqlite'}")
    try:
        record = SQLAlchemyExperimentExecutionDAO(sessions).read(555)
        assert record is not None and record.status == "running"
        assert record.finished_at is None and record.error is None
    finally:
        sessions.close()
