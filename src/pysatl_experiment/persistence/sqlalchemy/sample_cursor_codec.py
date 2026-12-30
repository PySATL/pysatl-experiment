"""Opaque keyset cursors for sample DAOs."""

import base64
import binascii
import json
from dataclasses import asdict

from pysatl_experiment.persistence.models.generated_sample_key import GeneratedSampleKey
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery


class SampleCursorCodec:
    """Encode and validate continuation keys for sample reads."""

    @staticmethod
    def encode(query: GeneratedSampleQuery, operation: str, key: GeneratedSampleKey) -> str:
        """Bind a continuation key to the query and operation."""
        data = {"version": 1, "query": asdict(query), "operation": operation, "key": asdict(key)}
        return base64.urlsafe_b64encode(json.dumps(data, sort_keys=True).encode()).decode()

    @staticmethod
    def decode(query: GeneratedSampleQuery, operation: str, cursor: str) -> GeneratedSampleKey:
        """Validate the cursor and return its last delivered key."""
        try:
            data = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if data["version"] != 1 or data["query"] != asdict(query) or data["operation"] != operation:
                raise ValueError("Cursor belongs to another query or read operation")
            key = GeneratedSampleKey(**data["key"])
            if (
                key.experiment_name != query.experiment_name
                or (query.series_id is not None and key.series_id != query.series_id)
                or (query.sample_size is not None and key.sample_size != query.sample_size)
                or (query.sample_index_start is not None and key.sample_index < query.sample_index_start)
                or (query.sample_index_stop is not None and key.sample_index >= query.sample_index_stop)
            ):
                raise ValueError("Cursor key is outside the query")
            return key
        except (ValueError, TypeError, KeyError, AttributeError, binascii.Error) as error:
            raise ValueError("Invalid or mismatched sample cursor") from error
