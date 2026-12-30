"""Reproducible generation addressed by series, sample size, and zero-based index."""

import hashlib
import json
from dataclasses import asdict
from typing import ClassVar

from numpy.random import PCG64, Generator, SeedSequence

from pysatl_experiment.service.abstract_sample_generator import AbstractSampleGenerator
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec
from pysatl_experiment.types.sample import Sample


class IndexedSampleGenerator:
    """Generate an individual sample without depending on previous calls or workers.

    The same purpose, resolved specification, seed, size, and index produce the same
    observations for a compliant generator in a compatible software environment.
    Both the seed derivation algorithm and implementation revisions enter the
    series identity. Requested sample counts and task boundaries do not.
    """

    seed_revision: ClassVar[str] = "seedsequence-pcg64-v1"

    CALIBRATION: ClassVar[str] = "calibration"
    EVALUATION: ClassVar[str] = "evaluation"
    MEASUREMENT: ClassVar[str] = "measurement"
    BAHADUR_NULL: ClassVar[str] = "bahadur_null"

    def __init__(
        self, generator: AbstractSampleGenerator, spec: ResolvedGeneratorSpec, seed: int, *, purpose: str = ""
    ) -> None:
        self._series_id = self.series_id_for(spec, seed, purpose=purpose)
        self._seed = seed
        self._generator = generator

    @property
    def series_id(self) -> str:
        """Return the logical generation series used by planning and storage keys."""
        return self._series_id

    @classmethod
    def series_id_for(cls, spec: ResolvedGeneratorSpec, seed: int, *, purpose: str = "") -> str:
        """Identify resolved generation and RNG rules without creating a generator."""
        cls._require_index(seed, "seed")
        payload = {"generator": asdict(spec), "seed": seed, "seed_revision": cls.seed_revision}
        # Keep the unscoped base used by labelled-v1/v2 and standalone callers.
        if purpose:
            payload["purpose"] = purpose
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return f"sample-series-v1:{hashlib.sha256(serialized.encode('utf-8')).hexdigest()}"

    @classmethod
    def monte_carlo_seed(cls, spec: ResolvedGeneratorSpec | str, seed: int, size: int) -> int:
        """Seed the native sequential null simulation independently for each size."""
        cls._require_index(size, "size", minimum=1)
        cls._require_index(seed, "seed")
        series = (
            f"default-null:{spec}:{seed}"
            if isinstance(spec, str)
            else cls.series_id_for(spec, seed, purpose="monte_carlo")
        )
        return int.from_bytes(hashlib.sha256(f"{series}:{size}".encode()).digest(), "little")

    def generate(self, size: int, sample_index: int) -> Sample:
        """Generate a single indexed sample using a fresh explicit PCG64 stream."""
        self._require_index(size, "size", minimum=1)
        self._require_index(sample_index, "sample_index")
        digest = hashlib.sha256(self._series_id.encode("utf-8")).digest()
        series_words = [int.from_bytes(digest[offset : offset + 4], "little") for offset in range(0, len(digest), 4)]
        sequence = SeedSequence([self._seed, *series_words, size, sample_index])
        return self._generator.generate(size, Generator(PCG64(sequence)))

    @staticmethod
    def _require_index(value: int, name: str, *, minimum: int = 0) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}")
