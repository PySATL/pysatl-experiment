"""Property and fuzz checks for opaque sample continuation cursors."""

import base64
import json
from dataclasses import asdict, replace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from pysatl_experiment.persistence.models import GeneratedSampleKey
from pysatl_experiment.persistence.queries import GeneratedSampleQuery
from pysatl_experiment.persistence.sqlalchemy import SampleCursorCodec


CURSOR_ERROR = "Invalid or mismatched sample cursor"
QUERY = GeneratedSampleQuery(
    experiment_name="experiment",
    series_id="series",
    sample_size=16,
    sample_index_start=2,
    sample_index_stop=8,
)
KEY = GeneratedSampleKey("experiment", "series", 16, 4)


def _cursor_payload() -> dict[str, object]:
    return {"version": 1, "query": asdict(QUERY), "operation": "read", "key": asdict(KEY)}


def _encode_payload(payload: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def _assert_invalid_cursor(
    query: GeneratedSampleQuery,
    operation: str,
    cursor: str,
    *,
    expected_cause: str | None = None,
) -> None:
    with pytest.raises(ValueError) as exc_info:
        SampleCursorCodec.decode(query, operation, cursor)
    assert str(exc_info.value) == CURSOR_ERROR
    assert exc_info.value.__cause__ is not None
    if expected_cause is not None:
        assert str(exc_info.value.__cause__) == expected_cause


def test_cursor_has_canonical_payload() -> None:
    cursor = SampleCursorCodec.encode(QUERY, "read", KEY)
    expected = base64.urlsafe_b64encode(json.dumps(_cursor_payload(), sort_keys=True).encode()).decode()
    assert cursor == expected
    assert json.loads(base64.urlsafe_b64decode(cursor)) == _cursor_payload()


def test_urlsafe_base64_alphabet_is_preserved() -> None:
    query = GeneratedSampleQuery(experiment_name="experiment~", series_id="series~")
    key = GeneratedSampleKey("experiment~", "series~", 1, 0)
    cursor = SampleCursorCodec.encode(query, "read", key)
    assert set(cursor) & set("-_")
    assert SampleCursorCodec.decode(query, "read", cursor) == key


def test_invalid_base64_character_is_rejected() -> None:
    cursor = SampleCursorCodec.encode(QUERY, "read", KEY)
    _assert_invalid_cursor(QUERY, "read", cursor + "!")


def test_cursor_rejects_version_mismatch() -> None:
    payload = _cursor_payload()
    payload["version"] = 2
    _assert_invalid_cursor(
        QUERY,
        "read",
        _encode_payload(payload),
        expected_cause="Cursor belongs to another query or read operation",
    )


@pytest.mark.parametrize(
    "key",
    [
        replace(KEY, experiment_name="other"),
        replace(KEY, series_id="other"),
        replace(KEY, sample_size=17),
        replace(KEY, sample_index=1),
        replace(KEY, sample_index=8),
    ],
    ids=["experiment", "series", "sample-size", "below-start", "at-stop"],
)
def test_cursor_rejects_every_out_of_query_key_dimension(key: GeneratedSampleKey) -> None:
    _assert_invalid_cursor(
        QUERY,
        "read",
        SampleCursorCodec.encode(QUERY, "read", key),
        expected_cause="Cursor key is outside the query",
    )


def test_cursor_accepts_inclusive_lower_bound_and_unbounded_dimensions() -> None:
    lower_bound_key = replace(KEY, sample_index=2)
    lower_cursor = SampleCursorCodec.encode(QUERY, "read", lower_bound_key)
    assert SampleCursorCodec.decode(QUERY, "read", lower_cursor) == lower_bound_key

    unbounded_query = GeneratedSampleQuery(experiment_name="experiment")
    unbounded_key = GeneratedSampleKey("experiment", "another-series", 999, 0)
    unbounded_cursor = SampleCursorCodec.encode(unbounded_query, "read", unbounded_key)
    assert SampleCursorCodec.decode(unbounded_query, "read", unbounded_cursor) == unbounded_key


@pytest.mark.parametrize("payload", [None, [], "text", 1, {}, {"version": 1}])
def test_non_object_and_incomplete_payloads_have_stable_error(payload: object) -> None:
    _assert_invalid_cursor(QUERY, "read", _encode_payload(payload))


@st.composite
def query_and_key(draw: st.DrawFn) -> tuple[GeneratedSampleQuery, GeneratedSampleKey]:
    """Generate a bounded query and a key that belongs to it."""
    start = draw(st.integers(min_value=0, max_value=50))
    stop = draw(st.integers(min_value=start + 1, max_value=start + 40))
    size = draw(st.integers(min_value=1, max_value=128))
    index = draw(st.integers(min_value=start, max_value=stop - 1))
    query = GeneratedSampleQuery(
        experiment_name="experiment",
        series_id="series" if draw(st.booleans()) else None,
        sample_size=size if draw(st.booleans()) else None,
        sample_index_start=start,
        sample_index_stop=stop,
    )
    return query, GeneratedSampleKey("experiment", "series", size, index)


@given(case=query_and_key(), operation=st.sampled_from(("read", "read_keys")))
@settings(max_examples=50, deadline=None)
def test_cursor_round_trip_and_operation_binding(
    case: tuple[GeneratedSampleQuery, GeneratedSampleKey], operation: str
) -> None:
    """A valid cursor restores its key but cannot cross read operations."""
    query, key = case
    cursor = SampleCursorCodec.encode(query, operation, key)
    assert SampleCursorCodec.decode(query, operation, cursor) == key
    other_operation = "read_keys" if operation == "read" else "read"
    _assert_invalid_cursor(query, other_operation, cursor)


@given(case=query_and_key())
@settings(max_examples=30, deadline=None)
def test_cursor_cannot_cross_query_or_leave_bounds(case: tuple[GeneratedSampleQuery, GeneratedSampleKey]) -> None:
    """Query identity and half-open bounds are validated on every decode."""
    query, key = case
    cursor = SampleCursorCodec.encode(query, "read", key)
    _assert_invalid_cursor(replace(query, experiment_name="other"), "read", cursor)
    assert query.sample_index_stop is not None
    outside = SampleCursorCodec.encode(query, "read", replace(key, sample_index=query.sample_index_stop))
    _assert_invalid_cursor(query, "read", outside)


@given(payload=st.binary(max_size=128))
@example(payload=b"")
@example(payload=b"null")
@example(payload=b"{}")
@example(payload=b"\xff")
@settings(max_examples=60, deadline=None)
def test_arbitrary_base64_payload_is_rejected_without_leaking_exceptions(payload: bytes) -> None:
    """Malformed base64 JSON payloads have one stable public failure mode."""
    query = GeneratedSampleQuery(experiment_name="experiment")
    cursor = base64.urlsafe_b64encode(payload).decode()
    _assert_invalid_cursor(query, "read", cursor)
