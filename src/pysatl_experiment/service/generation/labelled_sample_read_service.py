"""Stream the configured portion of a stored labelled dataset."""

from collections.abc import Iterator

from pysatl_experiment.persistence.abstract_generated_sample_dao import AbstractGeneratedSampleDAO
from pysatl_experiment.persistence.models.labelled_sample import LabelledSample
from pysatl_experiment.persistence.queries.generated_sample_query import GeneratedSampleQuery
from pysatl_experiment.service.abstract_labelled_series_resolver import AbstractLabelledSeriesResolver
from pysatl_experiment.service.generation.generated_sample_reader import GeneratedSampleReader
from pysatl_experiment.types.configuration.generation_only_experiment_config import GenerationOnlyExperimentConfig


class LabelledSampleReadService:
    """Select one labelled series without planning or executing the experiment."""

    def __init__(self, samples: AbstractGeneratedSampleDAO, resolver: AbstractLabelledSeriesResolver) -> None:
        self._samples = samples
        self._resolver = resolver

    def iter_samples(
        self, config: GenerationOnlyExperimentConfig, *, sample_size: int | None = None, batch_size: int = 256
    ) -> Iterator[LabelledSample]:
        """Yield samples in configured size order and ascending index order.

        Select all configured sizes unless sample_size restricts the read to one.
        Invalid filters and incomplete intervals raise ValueError during iteration.
        The caller owns the storage lifetime throughout the traversal.
        """
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        sizes = config.generate.sample_sizes
        if sample_size is not None:
            if isinstance(sample_size, bool) or not isinstance(sample_size, int) or sample_size not in sizes:
                raise ValueError("sample_size must be a configured size")
            sizes = [sample_size]

        series = self._resolver.resolve(config)
        for size in sizes:
            query = GeneratedSampleQuery(
                experiment_name=config.experiment_name,
                series_id=series.series_id,
                sample_size=size,
                sample_index_start=0,
                sample_index_stop=config.generate.samples_count,
                labelled_only=True,
            )
            yield from GeneratedSampleReader(self._samples, query, batch_size, labelled=True)
