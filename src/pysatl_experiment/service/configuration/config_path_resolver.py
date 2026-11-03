"""Resolve user paths relative to configuration files and built-in template names."""

from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from typing_extensions import override

from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.abstract_config_path_resolver import AbstractConfigPathResolver
from pysatl_experiment.types.configuration.config_issue import ConfigIssue
from pysatl_experiment.types.configuration.raw_config import RawConfig
from pysatl_experiment.utils.resource_paths import get_report_templates_dir


class ConfigPathResolver(AbstractConfigPathResolver):
    """Normalize file references without creating directories or opening databases."""

    def __init__(self, templates_dir: Path | None = None) -> None:
        self._templates_dir = templates_dir

    @override
    def resolve(self, raw: RawConfig, source_path: Path) -> RawConfig:
        """Resolve SQLite files, custom templates, built-in names, and output paths."""
        if not source_path.is_absolute():
            raise ValueError("source_path must be absolute")
        values = raw.to_dict()
        issues: list[ConfigIssue] = []
        connection = values.get("storage_connection")
        if isinstance(connection, str):
            try:
                values["storage_connection"] = self._connection(connection, source_path)
            except (ArgumentError, ValueError):
                issues.append(ConfigIssue(("storage_connection",), "invalid_connection", "Invalid database URL"))
        reports = values.get("reports", [])
        if isinstance(reports, list):
            for index, report in enumerate(reports):
                if isinstance(report, dict):
                    issues.extend(self._report(report, index, source_path))
        if issues:
            raise ConfigValidationError(issues, source_path=source_path)
        return RawConfig(values)

    def _report(self, report: dict[str, Any], index: int, source_path: Path) -> list[ConfigIssue]:
        issues: list[ConfigIssue] = []
        prefix: tuple[str | int, ...] = ("reports", index)
        builtin = "template" in report
        custom = "template_path" in report
        if builtin == custom:
            return [ConfigIssue(prefix, "template_selection", "Specify exactly one of template and template_path")]
        try:
            if builtin:
                name = report.pop("template")
                if not isinstance(name, str) or not name or Path(name).name != name or "\\" in name:
                    raise ValueError("Built-in template must be a name without directories")
                directory = self._templates_dir if self._templates_dir is not None else get_report_templates_dir()
                template = directory / (name if name.endswith(".html") else name + ".html")
                report["template_path"] = template.resolve()
            else:
                report["template_path"] = self._path(report["template_path"], source_path)
            if not report["template_path"].is_file():
                raise ValueError("Report template file does not exist")
        except (ValueError, OSError) as error:
            issues.append(
                ConfigIssue(prefix + ("template" if builtin else "template_path",), "invalid_template", str(error))
            )
        if "results_path" in report:
            try:
                report["results_path"] = self._path(report["results_path"], source_path)
                if report["results_path"].exists() and not report["results_path"].is_dir():
                    raise ValueError("Report output path must be a directory")
            except (ValueError, OSError) as error:
                issues.append(ConfigIssue(prefix + ("results_path",), "invalid_path", str(error)))
        return issues

    @staticmethod
    def _path(value: object, source_path: Path) -> Path:
        if not isinstance(value, (str, Path)) or not str(value).strip() or "\x00" in str(value):
            raise ValueError("Expected a nonempty file path")
        path = Path(value).expanduser()
        return (path if path.is_absolute() else source_path.parent / path).resolve()

    @classmethod
    def _connection(cls, value: str, source_path: Path) -> str:
        url = make_url(value)
        if url.get_backend_name() != "sqlite":
            return value
        if url.host is not None or url.username is not None or url.password is not None or url.port is not None:
            raise ValueError("SQLite URLs must not specify a server or credentials")
        if url.query.get("uri") == "true":
            raise ValueError("SQLite URI filenames are not supported; use a file URL or :memory:")
        if not url.database or url.database == ":memory:":
            return value
        return url.set(database=str(cls._path(url.database, source_path))).render_as_string(hide_password=False)
