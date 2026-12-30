"""Read an existing labelled dataset without running the experiment."""

from collections.abc import Iterator
from pathlib import Path

from pysatl_experiment.factory.provider.generation_only_experiment_provider import GenerationOnlyExperimentProvider
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.service.configuration.experiment_config_service import ExperimentConfigService


def iter_labelled_samples(
    config: str | Path, *, sample_size: int | None = None, batch_size: int = 256
) -> Iterator[LabelledSample]:
    """Read the configured experiment, distribution and series in size and index order.

    The file determines the storage, series, sizes and index bounds. Only the
    current series is read, even when reuse has retained older observations.
    Finish generation before reading. Missing rows raise ValueError when the
    corresponding batch is reached. Reading never runs or overwrites a dataset.
    """
    provider = GenerationOnlyExperimentProvider()
    settings = ExperimentConfigService(provider.create_config_parser()).load(config)
    with provider.open_samples(settings) as service:
        yield from service.iter_samples(settings, sample_size=sample_size, batch_size=batch_size)
