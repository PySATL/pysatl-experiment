"""Generation interval with per-sample parameter rules."""

from dataclasses import dataclass

from pysatl_experiment.types.planning.generation_task import GenerationTask


@dataclass(frozen=True)
class LabelledGenerationTask(GenerationTask):
    """Override the specified generator arguments with independent uniform draws."""

    intervals: tuple[tuple[str, float, float], ...] = ()
