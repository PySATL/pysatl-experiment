"""Resolve transient connection options independently of registry storage."""

from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.utils.storage_connection import public_connection


def runtime_connection(loader: ConfigLoader, registration: ExperimentRegistration) -> str:
    """Use source credentials only for the registered database and experiment."""
    target = registration.storage_connection
    if target.startswith("sqlite") or not registration.config_path.is_file():
        return target
    try:
        raw = loader.load(registration.config_path).raw
        candidate = raw.get("storage_connection")
        if (
            raw.get("experiment_name") == registration.experiment_name
            and raw.get("experiment_type") == registration.experiment_type
            and isinstance(candidate, str)
            and public_connection(candidate) == target
        ):
            return candidate
    except ValueError:
        pass
    return target
