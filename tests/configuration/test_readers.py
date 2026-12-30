"""Tests for lossless raw values and strict source readers."""

import json
from pathlib import Path
from typing import Any

import pytest
from typing_extensions import override

from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.service.abstract_config_reader import AbstractConfigReader
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.json_config_reader import JsonConfigReader
from pysatl_experiment.service.configuration.yaml_config_reader import YamlConfigReader
from pysatl_experiment.types.configuration.raw_config import RawConfig


def test_raw_config_does_not_validate_business_fields_or_share_mutations() -> None:
    original: dict[str, Any] = {"unknown": [1], "empty": None}
    raw = RawConfig(original)
    original["unknown"].append(2)
    copy = raw.get("unknown")
    assert isinstance(copy, list)
    copy.append(3)
    raw.to_dict()["unknown"].append(4)
    assert raw.to_dict() == {"unknown": [1], "empty": None}
    assert raw.has_field("empty") and not raw.has_field("missing")
    marker = object()
    assert raw.get("missing", marker) is marker
    assert raw.get("empty", marker) is None


@pytest.mark.parametrize("value", [[], None, {1: "invalid"}])
def test_raw_config_requires_string_key_mapping(value: list[str] | None | dict[int, str]) -> None:
    with pytest.raises(TypeError):
        RawConfig(value)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "reader, content",
    [
        (JsonConfigReader(), '{"a": 1, "a": 2}'),
        (JsonConfigReader(), '{"x": {"a": 1, "a": 2}}'),
        (JsonConfigReader(), '{"x": NaN}'),
        (JsonConfigReader(), "[]"),
        (JsonConfigReader(), ""),
        (YamlConfigReader(), "a: 1\na: 2"),
        (YamlConfigReader(), "x: {a: 1, a: 2}"),
        (YamlConfigReader(), "- a"),
        (YamlConfigReader(), ""),
        (YamlConfigReader(), "1: a"),
        (YamlConfigReader(), "!!python/object/apply:os.system [echo unsafe]"),
        (YamlConfigReader(), "a: 1\n---\na: 2"),
    ],
)
def test_readers_reject_invalid_documents(reader: AbstractConfigReader, content: str) -> None:
    with pytest.raises(ConfigReadError):
        reader.read(content)


@pytest.mark.parametrize(
    "reader,content",
    [
        (JsonConfigReader(), '{"name": "α", "optional": null, "extra": [1]}'),
        (YamlConfigReader(), "# comment\nname: α\noptional: null\nextra: [1]"),
    ],
)
def test_readers_preserve_unknown_fields_and_null(reader: AbstractConfigReader, content: str) -> None:
    assert reader.read(content).to_dict() == {"name": "α", "optional": None, "extra": [1]}


def test_loader_records_absolute_source_and_syntax_location(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text('{\n"a": }')
    with pytest.raises(ConfigReadError) as error:
        ConfigLoader().load(path)
    assert error.value.source_path == path
    assert error.value.line == 2 and error.value.column is not None


@pytest.mark.parametrize("suffix", [".yaml", ".yml", ".JSON"])
def test_loader_handles_extensions_and_utf8_bom(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / ("config" + suffix)
    path.write_text("\ufeff" + json.dumps({"preserved": 1}), encoding="utf-8")
    loaded = ConfigLoader().load(path)
    assert loaded.raw.get("preserved") == 1
    assert loaded.source_path == path


@pytest.mark.parametrize("filename, content", [("bad.json", b"\xff"), ("absent.json", None), ("config.xml", b"<a/>")])
def test_loader_reports_io_encoding_and_format_errors(tmp_path: Path, filename: str, content: bytes | None) -> None:
    path = tmp_path / filename
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ConfigReadError) as error:
        ConfigLoader().load(path)
    assert error.value.source_path == path


def test_reader_extension_does_not_require_changing_loader(tmp_path: Path) -> None:
    class CustomReader(AbstractConfigReader):
        @override
        def read(self, content: str) -> RawConfig:
            return RawConfig({"custom": content})

    path = tmp_path / "sample.custom"
    path.write_text("value")
    assert ConfigLoader({".custom": CustomReader()}).load(path).raw.get("custom") == "value"


def test_json_rejects_overflowing_numeric_literals() -> None:
    with pytest.raises(ConfigReadError, match="range"):
        JsonConfigReader().read('{"value": 1e9999}')
