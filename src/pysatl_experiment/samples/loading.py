"""Load a validated sample batch through the storage contract."""

from pysatl_experiment.persistence.contracts.random_values import IRandomValuesStorage
from pysatl_experiment.persistence.models.random_values import RandomValuesFilter
from pysatl_experiment.types import Sample

from .random_values_iterator import RandomValuesIterator
from .sample_batch import SampleBatch
from .sample_set_spec import SampleSetSpec


def load_sample_batch(storage: IRandomValuesStorage, spec: SampleSetSpec) -> SampleBatch:
    """Select matching parameters before applying the requested sample count."""
    query = RandomValuesFilter(
        experiment_name=spec.experiment_name,
        generator_code=spec.generator_code,
        sample_size=spec.sample_size,
    )
    samples = []
    for row in RandomValuesIterator(storage, query, batch_size=min(1000, spec.samples_count)):
        if row.generator_parameters != spec.generator_parameters:
            continue
        samples.append(Sample(values=row.data))
        if len(samples) == spec.samples_count:
            break
    if len(samples) < spec.samples_count:
        raise ValueError("Not enough data in storage for the requested sample set.")
    return SampleBatch(spec=spec, samples=samples)
