"""Keep database passwords out of persistent metadata and CLI output."""

import json
from urllib.parse import quote, quote_plus

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def public_connection(connection: str) -> str:
    """Retain database identity and driver options without authentication values."""
    try:
        url = make_url(connection)
    except (ArgumentError, ValueError):
        if "://" in connection:
            raise ValueError("Invalid database connection") from None
        return connection
    sensitive = [
        key
        for key in url.query
        if key.casefold() in {"password", "passwd", "pwd", "sslpassword", "access_token", "token"}
    ]
    if not sensitive and url.password is None:
        return connection
    return url._replace(password=None).difference_update_query(sensitive).render_as_string()


def public_snapshot(snapshot: str) -> str:
    """Remove embedded credentials from current or historical configuration JSON."""
    data = json.loads(snapshot)
    if isinstance(data, dict) and isinstance(connection := data.get("storage_connection"), str):
        safe = public_connection(connection)
        if safe != connection:
            data["storage_connection"] = safe
            return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return snapshot


def public_error(message: str, snapshot: str) -> str:
    """Remove literal and URL-encoded database passwords from failure details."""
    data = json.loads(snapshot)
    if not isinstance(data, dict) or not isinstance(connection := data.get("storage_connection"), str):
        return message
    safe = public_connection(connection)
    if connection == safe:
        return message
    url = make_url(connection)
    values = [url.password] if url.password else []
    for key, entries in url.normalized_query.items():
        if key not in make_url(safe).query:
            values.extend(entries)
    message = message.replace(connection, safe)
    for value in values:
        if value:
            for form in (quote_plus(value), quote(value, safe=""), value):
                message = message.replace(form, "***")
    return message
