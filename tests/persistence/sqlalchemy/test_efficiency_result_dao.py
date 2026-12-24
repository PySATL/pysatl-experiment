"""Persist efficiency estimates with immutable retries and scoped cleanup."""

from dataclasses import replace
from pathlib import Path

import pytest

from pysatl_experiment.persistence.sqlalchemy import (
    SQLAlchemyEfficiencyResultDAO,
    SQLAlchemySessionManager,
)
from pysatl_experiment.persistence.sqlalchemy.models.orm_base import ORMBase
from pysatl_experiment.types.efficiency import (
    EfficiencyEstimate,
    PowerPoint,
)


def _efficiency(analytic: float | None = 0.25) -> EfficiencyEstimate:
    return EfficiencyEstimate(
        0.5,
        0.1,
        (0.3, 0.7),
        (PowerPoint(8, "r8", 10, 4), PowerPoint(16, "r16", 10, 8)),
        analytic,
    )


def test_estimates_round_trip_survive_reopen_and_conflicts_are_atomic(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'efficiency.sqlite'}"
    sessions = SQLAlchemySessionManager(url)
    original = _efficiency()
    legacy = _efficiency(None)
    try:
        ORMBase.metadata.create_all(sessions.engine)
        dao = SQLAlchemyEfficiencyResultDAO(sessions)
        dao.write_batch("exp", 7, {"hl": original, "legacy": legacy})
        dao.write_batch("exp", 7, {"hl": original})
        assert dao.read("exp", "hl") == original
        assert dao.read("exp", "legacy") == legacy
        assert dao.read("other", "hl") is None

        with pytest.raises(ValueError, match="Conflicting"):
            dao.write_batch("exp", 7, {"new": original, "hl": replace(original, rho=0.6)})
        assert dao.read("exp", "new") is None
        assert dao.read("exp", "hl") == original

        with pytest.raises(ValueError, match="Conflicting"):
            dao.write_batch("exp", 8, {"hl": original})
    finally:
        sessions.close()

    reopened = SQLAlchemySessionManager(url)
    try:
        dao = SQLAlchemyEfficiencyResultDAO(reopened)
        assert dao.read("exp", "hl") == original
    finally:
        reopened.close()


def test_delete_removes_only_selected_experiment_estimates(tmp_path: Path) -> None:
    sessions = SQLAlchemySessionManager(f"sqlite:///{tmp_path / 'scoped.sqlite'}")
    try:
        ORMBase.metadata.create_all(sessions.engine)
        dao = SQLAlchemyEfficiencyResultDAO(sessions)
        original = _efficiency()
        foreign = _efficiency(0.75)
        dao.write_batch("exp", 7, {"hl": original})
        dao.write_batch("foreign", 7, {"hl": foreign})

        dao.delete("exp")

        assert dao.read("exp", "hl") is None
        assert dao.read("foreign", "hl") == foreign
    finally:
        sessions.close()
