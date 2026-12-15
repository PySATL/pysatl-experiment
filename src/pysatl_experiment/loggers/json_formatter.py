"""
JSON logging formatter implementation.

This module provides a logging formatter that serializes log records
into JSON objects. The formatter converts selected ``LogRecord``
attributes into a dictionary representation and serializes the result
using the standard JSON encoder.

The formatter is intended for machine-readable logging targets such as
log aggregation systems, centralized monitoring platforms and structured
logging pipelines.

The set of exported log record attributes is configurable through a
mapping between JSON field names and ``LogRecord`` attributes.
"""

import json
import logging
from collections.abc import Mapping
from typing import TypedDict, cast

from typing_extensions import override


class DefaultFieldMap(TypedDict):
    """
    Typed schema of the default JSON field mapping.

    Keys are output JSON field names, values are ``LogRecord`` attribute
    names. Custom mappings passed by callers are not constrained to
    these keys and are typed as ``Mapping[str, str]``.
    """

    timestamp: str
    level: str
    logger: str
    message: str


#: Default mapping between JSON output fields and ``LogRecord`` attributes,
#: used when the caller does not supply a custom one.
DEFAULT_FIELD_MAP: DefaultFieldMap = {
    "timestamp": "asctime",
    "level": "levelname",
    "logger": "name",
    "message": "message",
}


# Attributes every LogRecord carries plus the ones derived during formatting;
# everything else on ``record.__dict__`` is caller-supplied context.
_STANDARD_RECORD_ATTRS = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """
    Structured JSON formatter for Python logging.

    This formatter converts log records into dictionaries and serializes
    them as JSON strings. Individual output fields can be customized
    through a mapping between JSON keys and ``LogRecord`` attributes.

    Parameters
    ----------
    fmt_dict : Mapping[str, str] or None, default=None
        Mapping between output JSON field names and ``LogRecord``
        attribute names.

        If omitted, a default schema containing timestamp, level,
        logger name and message is used.

    time_format : str, default="%Y-%m-%dT%H:%M:%S"
        Timestamp format used when formatting log timestamps.

    msec_format : str, default="%s.%03dZ"
        Millisecond formatting template appended to formatted
        timestamps.

    include_extra : bool, default=True
        When enabled, non-standard ``LogRecord`` attributes (typically
        supplied via the ``extra`` argument of logging calls, e.g. by
        ``ExperimentContextAdapter``) are exported as additional JSON
        fields. Mapped fields take precedence over extra attributes.

    Notes
    -----
        The formatter follows the standard ``logging.Formatter`` lifecycle
        and integrates with Python's logging infrastructure.
    """

    def __init__(
        self,
        fmt_dict: Mapping[str, str] | None = None,
        time_format: str = "%Y-%m-%dT%H:%M:%S",
        msec_format: str = "%s.%03dZ",
        include_extra: bool = True,
    ):
        """
        Initialize the JSON formatter.

        Parameters
        ----------
        fmt_dict : Mapping[str, str] or None, default=None
            Mapping between JSON field names and ``LogRecord`` attributes.

        time_format : str, default="%Y-%m-%dT%H:%M:%S"
            Format string used when rendering timestamps.

        msec_format : str, default="%s.%03dZ"
            Format string used for millisecond formatting.

        include_extra : bool, default=True
            Export non-standard record attributes as additional fields.
        """
        # dictConfig may pass explicit None positionals; fall back to defaults.
        time_format = time_format or "%Y-%m-%dT%H:%M:%S"
        # dictConfig passes its ``style`` character ('%') as the third positional
        # argument; treat it as an absent msec template, but keep legitimate
        # values including the empty string (suppresses the millisecond suffix).
        if msec_format == "%":
            msec_format = "%s.%03dZ"
        if time_format is None:
            time_format = "%Y-%m-%dT%H:%M:%S"
        # Keep ``datefmt`` unset so ``formatTime`` takes the default branch and
        # appends milliseconds via ``default_msec_format`` (a custom ``datefmt``
        # would suppress the millisecond suffix).
        super().__init__(fmt=None, datefmt=None)
        self.default_time_format = time_format
        self.default_msec_format = msec_format

        # A TypedDict is a plain dict at runtime; the cast bridges mypy's
        # TypedDict-to-Mapping assignability gap.
        self.fmt_dict: Mapping[str, str] = (
            fmt_dict if fmt_dict is not None else cast(Mapping[str, str], DEFAULT_FIELD_MAP)
        )

        self.include_extra = include_extra

    @override
    def usesTime(self) -> bool:
        """
        Determine whether timestamp generation is required.

        Returns
        -------
        bool
            ``True`` if at least one configured output field references
            the ``asctime`` attribute, otherwise ``False``.

        Notes
        -----
        This method overrides the default implementation from
        ``logging.Formatter``.

        The decision is based on formatter field mappings rather than a
        format string.
        """
        return "asctime" in self.fmt_dict.values()

    @override
    def formatMessage(self, record) -> str:
        """
        Format the record message as a JSON string.

        Parameters
        ----------
        record : logging.LogRecord
            Log record being formatted.

        Returns
        -------
        str
            JSON serialization of the configured record fields.

        Notes
        -----
        The standard ``logging.Formatter`` interface requires this method.
        Unlike string-based formatters, the message is serialized together
        with the other configured fields as JSON.

        The method is not used by ``format`` itself, but is implemented
        honestly so that third-party integrations calling it directly
        receive a meaningful result instead of an exception. Missing
        derived attributes (``asctime``, ``message``) are computed on
        demand.
        """
        if self.usesTime() and not hasattr(record, "asctime"):
            record.asctime = self.formatTime(record, self.datefmt)
        if "message" in self.fmt_dict.values() and not hasattr(record, "message"):
            record.message = record.getMessage()
        return json.dumps(self.format_message_dict(record), default=str)

    def format_message_dict(self, record) -> dict:
        """
        Build a dictionary representation of a log record.

        Extracts configured attributes from the supplied ``LogRecord`` and
        returns them as a dictionary suitable for JSON serialization.

        Parameters
        ----------
        record : logging.LogRecord
            Log record being formatted.

        Returns
        -------
        dict
            Dictionary containing configured log fields.

        Raises
        ------
        KeyError
            Raised when a configured attribute does not exist on the
            supplied log record.

        Notes
        -----
        Field names in the returned dictionary correspond to keys defined
        in ``fmt_dict``.
        """
        return {fmt_key: record.__dict__[fmt_val] for fmt_key, fmt_val in self.fmt_dict.items()}

    @override
    def format(self, record) -> str:
        """
        Format a log record as a JSON string.

        Converts the supplied log record into a dictionary representation,
        enriches it with timestamp and exception information when
        applicable, and serializes the result as JSON.

        Parameters
        ----------
        record : logging.LogRecord
            Log record being formatted.

        Returns
        -------
        str
            JSON representation of the log record.

        Notes
        -----
        Exception tracebacks and stack traces are automatically included
        when available.

        The resulting JSON string is generated using ``json.dumps`` with
        ``default=str`` to support non-serializable values.
        """
        record.message = record.getMessage()

        if self.usesTime():
            record.asctime = self.formatTime(record, self.datefmt)

        message_dict = self.format_message_dict(record)

        if self.include_extra:
            for attr, value in record.__dict__.items():
                if attr not in _STANDARD_RECORD_ATTRS and attr not in message_dict:
                    message_dict[attr] = value

        if record.exc_info:
            # Cache the traceback text to avoid converting it multiple times
            # (it's constant anyway)
            if not record.exc_text:
                record.exc_text = self.formatException(record.exc_info)

        if record.exc_text:
            message_dict["exc_info"] = record.exc_text

        if record.stack_info:
            message_dict["stack_info"] = self.formatStack(record.stack_info)

        return json.dumps(message_dict, default=str)
