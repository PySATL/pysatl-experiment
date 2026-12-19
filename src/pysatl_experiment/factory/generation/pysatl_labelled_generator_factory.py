"""Check labelled generator arguments against library descriptors."""

from typing_extensions import override

from pysatl_experiment.exception.generator_resolution_error import GeneratorResolutionError
from pysatl_experiment.factory.generation.pysatl_sample_generator_factory import PysatlSampleGeneratorFactory
from pysatl_experiment.types.configuration.distribution_config import DistributionConfig
from pysatl_experiment.types.generation.resolved_generator_spec import ResolvedGeneratorSpec


class PysatlLabelledGeneratorFactory(PysatlSampleGeneratorFactory):
    """Reject invalid labels before overwrite can remove a dataset."""

    @override
    def resolve(self, distribution: DistributionConfig) -> ResolvedGeneratorSpec:
        """Check supplied bounds and ensure the backend preserves parameter names."""
        from pysatl_criterion import DistributionType
        from pysatl_criterion.utils.distribution import get_available_distribution_descriptor

        spec = super().resolve(distribution)
        try:
            descriptor = get_available_distribution_descriptor(DistributionType(spec.distribution_type))
        except StopIteration as error:
            raise GeneratorResolutionError("Missing distribution descriptor") from error
        parameters = {p.name: p for p in descriptor.parameters()}
        effective = dict(spec.parameters)
        for name, value in distribution.distribution_params.items():
            if name not in parameters or effective.get(name) != value:
                raise GeneratorResolutionError(f"Unsupported parameter {name!r}")
            validator = parameters[name].validator
            if validator is not None and not validator(value):
                raise GeneratorResolutionError(f"Invalid {spec.distribution_type}.{name} value: {value}")
        return spec
