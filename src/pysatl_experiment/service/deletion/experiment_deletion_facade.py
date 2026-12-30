"""Coordinate permanent deletion separately from experiment overwrite steps."""

from collections.abc import Mapping
from dataclasses import replace

from pysatl_experiment.persistence.abstract_experiment_deletion_dao import AbstractExperimentDeletionDAO
from pysatl_experiment.persistence.abstract_experiment_registry_dao import AbstractExperimentRegistryDAO
from pysatl_experiment.persistence.models.experiment_registration import ExperimentRegistration
from pysatl_experiment.service.configuration.config_loader import ConfigLoader
from pysatl_experiment.service.configuration.registered_connection import runtime_connection


class ExperimentDeletionFacade:
    """Delete database records first, then the configuration and its registration.

    The caller obtains confirmation before invoking deletion. Retaining a deleting
    registration on failure allows retry and prevents restarting partial cleanup.
    Filesystem operations and database commits are not one atomic transaction.
    """

    def __init__(
        self,
        registry: AbstractExperimentRegistryDAO,
        deleters: Mapping[str, AbstractExperimentDeletionDAO],
        *,
        loader: ConfigLoader | None = None,
    ) -> None:
        self._registry = registry
        self._deleters = dict(deleters)
        self._loader = loader if loader is not None else ConfigLoader()

    def find(self, name: str) -> ExperimentRegistration:
        """Return the exact registered target to display before confirmation."""
        registration = self._registry.read(name)
        if registration is None:
            raise ValueError(f"Unknown experiment: {name!r}")
        return registration

    def delete(self, registration: ExperimentRegistration) -> None:
        """Delete the confirmed target without discovering or executing an experiment plan."""
        deleter = self._deleters.get(registration.experiment_type)
        if deleter is None:
            raise ValueError(f"No deletion handler for experiment type: {registration.experiment_type!r}")
        self._check_source(registration)
        target = replace(registration, storage_connection=runtime_connection(self._loader, registration))
        deleter.validate(target)
        self._registry.begin_deletion(registration)
        try:
            deleter.delete(target)
            self._check_source(registration)
            registration.config_path.unlink(missing_ok=True)
            self._registry.remove(registration)
        finally:
            self._registry.release_deletion(registration)

    def _check_source(self, registration: ExperimentRegistration) -> None:
        if not registration.config_path.exists():
            return
        raw = self._loader.load(registration.config_path).raw
        if (
            raw.get("experiment_name") != registration.experiment_name
            or raw.get("experiment_type") != registration.experiment_type
        ):
            raise ValueError("Registered configuration now belongs to another experiment; refusing to delete it")
