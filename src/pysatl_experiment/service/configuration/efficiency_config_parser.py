"""Parse efficiency configurations through the registered strategies."""

from collections.abc import Collection

from pydantic import ValidationError
from typing_extensions import override

from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.types.configuration.config_issue import ConfigIssue
from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig


class EfficiencyConfigParser(AbstractConfigParser[EfficiencyExperimentConfig]):
    """Validate structure and reject strategy combinations unavailable to this provider."""

    def __init__(self, strategies: Collection[tuple[str, str]]) -> None:
        self._strategies = frozenset(strategies)

    @override
    def parse(self, raw: RawConfig) -> EfficiencyExperimentConfig:
        """Validate an efficiency document without accessing the source database."""
        try:
            config = EfficiencyExperimentConfig.model_validate(raw.to_dict())
        except ValidationError as error:
            raise ConfigValidationError(
                [
                    ConfigIssue(tuple(issue["loc"]), issue["type"], issue["msg"])
                    for issue in error.errors(include_input=False, include_context=False)
                ]
            ) from error
        if (config.measure, config.method) not in self._strategies:
            raise ConfigValidationError(
                [ConfigIssue(("method",), "unsupported_strategy", f"Unsupported {config.measure}/{config.method}")]
            )
        return config
