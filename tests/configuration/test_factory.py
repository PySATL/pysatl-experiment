"""Tests for factory-supplied parsers without criterion library discovery."""

import builtins
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from pysatl_experiment.factory import TimeComplexityExperimentFactory
from pysatl_experiment.service.configuration import TimeComplexityConfigParser
from pysatl_experiment.types.configuration import RawConfig


def test_factory_parser_does_not_import_criterion_library(
    document: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_import = builtins.__import__

    def import_without_criterion(
        name: str,
        global_ns: dict[str, Any] | None = None,
        local_ns: Mapping[str, Any] | None = None,
        fromlist: Sequence[str] = (),
        level: int = 0,
    ) -> ModuleType:
        if name.startswith("pysatl_criterion"):
            raise AssertionError("Configuration parsing must not depend on criterion discovery")
        return original_import(name, global_ns, local_ns, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", import_without_criterion)
    parser = TimeComplexityExperimentFactory().create_config_parser()
    assert isinstance(parser, TimeComplexityConfigParser)
    document["reports"] = []
    config = parser.parse(RawConfig(document))
    assert len(config.scenarios[0].criteria) == 10


def test_parser_preserves_criterion_identifiers_without_library_validation(
    document: dict[str, Any], tmp_path: Path
) -> None:
    document["reports"] = []
    document["scenarios"][0]["criteria"][0]["criterion_code"] = "CUSTOM_CRITERION"
    config = TimeComplexityExperimentFactory().create_config_parser().parse(RawConfig(document))
    assert config.scenarios[0].criteria[0].criterion_code == "CUSTOM_CRITERION"
