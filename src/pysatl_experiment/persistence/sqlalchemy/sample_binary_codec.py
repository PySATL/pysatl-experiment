"""Portable versioned encoding of immutable numeric samples."""

import numpy as np

from pysatl_experiment.types.sample import Sample


class SampleBinaryCodec:
    """Encode little-endian IEEE float64 values with an explicit format marker."""

    _HEADER = b"SATL\x01"

    def encode(self, sample: Sample) -> bytes:
        """Serialize observations independently of host byte order."""
        return self._HEADER + sample.values.astype("<f8", copy=False).tobytes()

    def decode(self, payload: bytes, *, size: int) -> Sample:
        """Reject unknown formats, wrong dimensions, and nonfinite observations."""
        if not payload.startswith(self._HEADER) or len(payload) != len(self._HEADER) + size * 8:
            raise ValueError("Invalid sample payload format or length")
        return Sample(np.frombuffer(payload, dtype="<f8", offset=len(self._HEADER)).astype(np.float64))
