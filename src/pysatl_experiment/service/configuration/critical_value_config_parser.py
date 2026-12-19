"""Parse critical value scenarios into validated Pydantic configurations."""

from pydantic import ValidationError
from typing_extensions import override

from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.abstract_config_parser import AbstractConfigParser
from pysatl_experiment.types.configuration.config_issue import ConfigIssue
from pysatl_experiment.types.configuration.critical_value_experiment_config import CriticalValueExperimentConfig
from pysatl_experiment.types.configuration.raw_config import RawConfig


class CriticalValueConfigParser(AbstractConfigParser[CriticalValueExperimentConfig]):
    """Validate normalized configuration values independently of their source."""

    @override
    def parse(self, raw: RawConfig) -> CriticalValueExperimentConfig:
        """Return a typed configuration without file access or experiment execution."""
        try:
            config = CriticalValueExperimentConfig.model_validate(raw.to_dict())
        except ValidationError as error:
            raise ConfigValidationError(
                [
                    ConfigIssue(tuple(issue["loc"]), issue["type"], issue["msg"])
                    for issue in error.errors(include_input=False, include_context=False)
                ],
            ) from error
        return config
