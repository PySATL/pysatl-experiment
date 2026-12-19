"""Atomic PDF conversion of a fully rendered HTML report."""

from pathlib import Path
from tempfile import NamedTemporaryFile

from typing_extensions import override

from pysatl_experiment.exception.report_render_error import ReportRenderError
from pysatl_experiment.service.abstract_html_to_pdf_converter import AbstractHTMLToPDFConverter


class Xhtml2PDFConverter(AbstractHTMLToPDFConverter):
    """Convert local HTML with xhtml2pdf, preserving existing PDFs on failure."""

    @override
    def convert(self, source: Path, destination: Path) -> None:
        """Resolve document resources relative to the rendered HTML location."""
        from xhtml2pdf import pisa

        temporary: Path | None = None
        try:
            with (
                source.open("rb") as html,
                NamedTemporaryFile(mode="w+b", suffix=".pdf", dir=destination.parent, delete=False) as output,
            ):
                temporary = Path(output.name)
                status = pisa.CreatePDF(src=html, dest=output, encoding="utf-8", path=str(source))
                if status.err:
                    raise ReportRenderError(f"HTML to PDF conversion failed with {status.err} errors")
                output.seek(0)
                if output.read(5) != b"%PDF-":
                    raise ReportRenderError("HTML to PDF conversion produced an invalid PDF")
            temporary.replace(destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
