"""Errors producing final report documents."""


class ReportRenderError(RuntimeError):
    """Rendering or document conversion could not produce a complete artifact."""
