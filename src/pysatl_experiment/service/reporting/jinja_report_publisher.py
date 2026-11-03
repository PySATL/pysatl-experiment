"""Publish streamed HTML and PDF artifacts through one atomic file workflow."""

from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile

from jinja2 import Environment, FileSystemLoader, StrictUndefined, Template

from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter
from pysatl_experiment.service.progress.abstract_progress_scope import AbstractProgressScope
from pysatl_experiment.types.configuration.report_config import ReportConfig


class JinjaReportPublisher:
    """Share template loading and file ownership across specialized reports."""

    def __init__(self, converter: AbstractHTMLToPDFConverter | None = None) -> None:
        self._converter = converter

    def template(self, report: ReportConfig) -> Template:
        """Load a strict template before creating any output artifacts."""
        if report.output_format == "pdf" and self._converter is None:
            raise ValueError("PDF output requires an HTML to PDF converter")
        environment = Environment(
            loader=FileSystemLoader(report.template_path.parent), autoescape=True, undefined=StrictUndefined
        )
        return environment.get_template(report.template_path.name)

    def publish(
        self,
        report: ReportConfig,
        fragments: Iterable[str],
        destination: Path,
        *,
        progress: AbstractProgressScope | None = None,
    ) -> Path:
        """Replace an output only after rendering and conversion succeed."""
        if progress is not None:
            progress.phase("Rendering HTML")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".html", dir=destination.parent, delete=False
            ) as html:
                temporary = Path(html.name)
                for fragment in fragments:
                    html.write(fragment)
            if report.output_format == "pdf":
                if self._converter is None:
                    raise ValueError("PDF output requires an HTML to PDF converter")
                if progress is not None:
                    progress.phase("Converting PDF")
                self._converter.convert(temporary, destination)
            else:
                temporary.replace(destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return destination
