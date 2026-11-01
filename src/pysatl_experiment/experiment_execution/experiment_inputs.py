"""Pure adapters from built-in configuration to runtime objects and storage queries."""

from pysatl_criterion import DistributionType
from pysatl_criterion.persistence.models.limit_distribution import LimitDistributionQuery
from pysatl_criterion.utils.generator import get_available_generator
from pysatl_criterion.utils.statistic import get_available_criteria

from pysatl_experiment.configuration.criteria_config import CriterionConfig
from pysatl_experiment.configuration.experiment_config import ExperimentConfig, PowerExperimentConfig
from pysatl_experiment.configuration.models.alternative import Alternative
from pysatl_experiment.persistence.models.power import PowerQuery
from pysatl_experiment.persistence.models.time_complexity import TimeComplexityQuery


class ExperimentInputs:
    """Adapt configuration without reading or changing persisted state."""

    def __init__(self, config: ExperimentConfig):
        self.config = config

    @property
    def sample_sizes(self) -> list[int]:
        """Read sample sizes from the step that owns them."""
        if isinstance(self.config, PowerExperimentConfig):
            return self.config.execute.sample_sizes
        return self.config.generate.sample_sizes

    @property
    def alternatives(self) -> list[Alternative]:
        """Adapt configured distributions to the power step's runtime objects."""
        return [
            Alternative(
                distribution_type=generator.code(),
                parameters=generator.parameters() | distribution.distribution_params,
            )
            for distribution, generator in zip(self.config.generate.distributions, self.generators(), strict=True)
        ]

    def generators(self):
        """Construct generators using midpoint values for parameter ranges."""
        generators = []
        for distribution in self.config.generate.distributions:
            parameters = {
                name: (sum(value) / 2 if isinstance(value, list) else value)
                for name, value in distribution.distribution_params.items()
            }
            generators.append(get_available_generator(DistributionType(distribution.distribution_type), parameters))
        return generators

    def hypothesis_generator_metadata(self):
        """Describe the single source distribution required by execution."""
        generators = self.generators()
        if len(generators) != 1:
            raise ValueError("This execution step currently requires one source distribution")
        generator = generators[0]
        parameters = generator.parameters() | self.config.generate.distributions[0].distribution_params
        return generator.code(), parameters, generator

    def criteria_config(self) -> list[CriterionConfig]:
        """Construct configured statistics and their storage identifiers."""
        execution = self.config.execute
        classes = {
            cls.short_code(): cls
            for cls in get_available_criteria(DistributionType(execution.hypothesis))
            if not getattr(cls, "__abstractmethods__", None)
        }
        return [
            CriterionConfig(
                criterion=item,
                criterion_code=classes[item.criterion_code].code(),
                statistics_class_object=classes[item.criterion_code](**(execution.hypothesis_params | item.parameters)),
            )
            for item in execution.criteria
        ]

    def result_queries(self):
        """Describe the results belonging to the configured computations."""
        for criterion in self.criteria_config():
            for size in self.sample_sizes:
                common = dict(
                    criterion_code=criterion.criterion_code,
                    criterion_parameters=criterion.criterion.parameters,
                    sample_size=size,
                )
                count = self.config.execute.monte_carlo_count
                if self.config.experiment_type == "time_complexity":
                    yield TimeComplexityQuery(
                        **common, experiment_name=self.config.experiment_name, samples_count=count
                    )
                elif self.config.experiment_type == "critical_value":
                    yield LimitDistributionQuery(**common, monte_carlo_count=count)
                elif isinstance(self.config, PowerExperimentConfig):
                    for alternative in self.alternatives:
                        for alpha in self.config.execute.significance_levels:
                            yield PowerQuery(
                                **common,
                                monte_carlo_count=count,
                                significance_level=alpha,
                                alternative_code=alternative.distribution_type,
                                alternative_parameters=alternative.parameters,
                            )
