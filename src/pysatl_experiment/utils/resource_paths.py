"""Locate bundled resources independently of the working directory."""

from pathlib import Path


def _resource_directory(name: str) -> Path:
    module = Path(__file__).resolve()
    for folder in (module.parents[1] / "resources", module.parents[3] / "resources"):
        templates = folder / name
        if templates.is_dir():
            return templates
    raise FileNotFoundError(f"Bundled {name} resources are missing")


def get_report_templates_dir() -> Path:
    """Return installed or source report templates, without using the old package."""
    return _resource_directory("report_templates")


def get_experiment_templates_dir() -> Path:
    """Return installed or source starter configurations."""
    return _resource_directory("experiment_templates")
