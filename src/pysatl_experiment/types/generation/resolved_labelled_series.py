"""Immutable metadata for one reproducible labelled sample series."""

from dataclasses import dataclass

from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


@dataclass(frozen=True)
class ResolvedLabelledSeries:
    """Pair the storage identifier with effective generator defaults and uniform bounds."""

    series_id: str
    generator_spec: ResolvedGeneratorSpec
    intervals: tuple[tuple[str, float, float], ...]
