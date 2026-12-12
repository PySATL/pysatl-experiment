"""Shared fixtures for configuration tests."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def document():
    path = (
        Path(__file__).resolve().parents[2] / "experiment_example/configs/time_complexity/normal_time_complexity.json"
    )
    return json.loads(path.read_text())
