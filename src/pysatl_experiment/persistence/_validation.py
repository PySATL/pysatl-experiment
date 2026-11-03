"""Shared validation of persistence identifiers and dimensions."""


def require_name(value: str, field: str) -> None:
    """Reject empty identifiers."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")


def require_integer(value: int, field: str, *, minimum: int = 0) -> None:
    """Reject booleans and integers below the permitted minimum."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field} must be an integer >= {minimum}")


def require_index_range(start: int | None, stop: int | None) -> None:
    """Validate a half-open sample-index range."""
    if start is not None:
        require_integer(start, "sample_index_start")
    if stop is not None:
        require_integer(stop, "sample_index_stop")
    if start is not None and stop is not None and start > stop:
        raise ValueError("sample_index_stop must be >= sample_index_start")
