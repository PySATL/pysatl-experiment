"""Provider registrations share command and deletion capabilities."""

from unittest.mock import create_autospec

import pytest

from pysatl_experiment.factory.provider import AbstractExperimentProvider, ExperimentProviderRegistry
from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.service.abstract_experiment_command_handler import AbstractExperimentCommandHandler


def test_registration_supplies_commands_and_cleanup_without_storage_assumptions() -> None:
    provider = create_autospec(AbstractExperimentProvider, instance=True)
    provider.kind = "custom_backend"
    command = create_autospec(AbstractExperimentCommandHandler, instance=True)
    cleanup = create_autospec(AbstractExperimentDeletionDAO, instance=True)
    provider.create_command_handler.return_value = command
    provider.create_deletion_handler.return_value = cleanup
    registration = create_autospec(AbstractExperimentRegistryDAO, instance=True)
    providers = ExperimentProviderRegistry([provider])

    assert providers.kinds == ("custom_backend",)
    assert providers.create_commands(registration, environment_id="host").get("custom_backend") is command
    assert providers.create_deletion_handlers() == {"custom_backend": cleanup}
    provider.create_command_handler.assert_called_once_with(registration, environment_id="host")
    provider.create_deletion_handler.assert_called_once_with()


@pytest.mark.parametrize("kind", ["", "   "])
def test_empty_kind_is_rejected(kind: str) -> None:
    provider = create_autospec(AbstractExperimentProvider, instance=True)
    provider.kind = kind
    with pytest.raises(ValueError, match="nonempty"):
        ExperimentProviderRegistry([provider])
    provider.create_command_handler.assert_not_called()
    provider.create_deletion_handler.assert_not_called()
