"""Coordinate source editing, navigation, validation, and exclusive saving."""

from collections.abc import Mapping
from pathlib import Path

import click

from pysatl_experiment.cli.interactive.abstract_configuration_flow import AbstractConfigurationFlow
from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.exception.config_read_error import ConfigReadError
from pysatl_experiment.exception.config_validation_error import ConfigValidationError
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.service.configuration.configuration_document_service import ConfigurationDocumentService
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class ConfigurationWizard:
    """Run provider-supplied dialogs independently of the terminal library."""

    def __init__(
        self,
        documents: ConfigurationDocumentService,
        flows: Mapping[str, AbstractConfigurationFlow | None],
        catalog: AbstractComponentCatalog,
        ui: AbstractWizardUI,
    ) -> None:
        self._documents, self._flows, self._catalog, self._ui = documents, dict(flows), catalog, ui

    def create(self, destination: Path, kind: str | None = None, name: str | None = None) -> Path:
        """Collect settings and save only after a successful user-requested validation."""
        if not self._flows:
            raise ValueError("No experiment providers are registered")
        if kind is None:
            kind = self._ui.select("Experiment type", {key: key.replace("_", " ").capitalize() for key in self._flows})
        if kind not in self._flows:
            raise ValueError(f"Unknown experiment type: {kind}")
        flow = self._flows[kind]
        if flow is None:
            raise ValueError(f"Experiment {kind!r} does not supply an interactive flow; use init --type {kind}")
        draft = ConfigurationDraft(self._documents.draft_raw(kind, name or destination.stem))
        self._documents.render(draft.to_raw(), destination)
        self._ui.show("Use arrows and Enter to choose; Space toggles criteria; Ctrl+C cancels without saving.")
        self._ui.show(f"Configuration: {destination.expanduser().resolve()}")
        for section in flow.sections:
            draft = self._edit(flow, section, draft)
        while True:
            self._ui.show(f"Experiment: {draft.values.get('experiment_name', '')} ({kind})")
            choices = {
                **{f"section:{key}": label for key, label in flow.sections.items()},
                "preview": "Preview configuration",
                "save": "Validate and save",
                "cancel": "Cancel",
            }
            action = self._ui.select("Review configuration — choose a section to change", choices)
            if action == "cancel":
                raise click.Abort()
            if action == "preview":
                self._ui.show(self._documents.render(draft.to_raw(), destination))
            elif action == "save":
                content = self._documents.render(draft.to_raw(), destination)
                try:
                    return self._documents.create(destination, content)
                except (ConfigValidationError, ConfigReadError, ValueError, TypeError) as error:
                    self._ui.show(f"Configuration is invalid. Edit the relevant section and try again.\n{error}")
            else:
                draft = self._edit(flow, action.removeprefix("section:"), draft)

    def _edit(self, flow: AbstractConfigurationFlow, section: str, draft: ConfigurationDraft) -> ConfigurationDraft:
        updated = draft.snapshot()
        try:
            flow.edit(section, updated, self._ui, self._catalog)
        except (ConfigValidationError, ValueError, TypeError) as error:
            self._ui.show(f"Section was not changed: {error}")
            return draft
        return updated
