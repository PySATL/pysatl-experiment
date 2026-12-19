"""Reusable input conversion for interactive configuration sections."""

import json
from collections.abc import Callable, Mapping
from typing import TypeVar

from pydantic import JsonValue

from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI
from pysatl_experiment.types.configuration.catalog_entry import CatalogEntry


ValueT = TypeVar("ValueT")


class WizardFields:
    """Retry invalid input locally while preserving the current default."""

    def __init__(self, ui: AbstractWizardUI) -> None:
        self.ui = ui

    def converted(self, message: str, default: str, convert: Callable[[str], ValueT]) -> ValueT:
        """Collect a value until its input conversion succeeds."""
        while True:
            value = self.ui.text(message, default)
            try:
                return convert(value)
            except (ValueError, TypeError) as error:
                self.ui.show(str(error))
                default = value

    def text(self, message: str, default: str = "") -> str:
        """Collect a nonempty string."""

        def nonempty(value: str) -> str:
            if not value.strip():
                raise ValueError("A nonempty value is required")
            return value.strip()

        return self.converted(message, default, nonempty)

    def integer(self, message: str, default: int, minimum: int = 1) -> int:
        """Collect an integer bounded from below."""

        def bounded(value: str) -> int:
            result = int(value)
            if result < minimum:
                raise ValueError(f"Enter an integer >= {minimum}")
            return result

        return self.converted(message, str(default), bounded)

    def json_value(self, message: str, default: JsonValue) -> JsonValue:
        """Collect a JSON value, allowing parameter arrays and nested mappings."""
        return self.converted(message, json.dumps(default), json.loads)

    def parameters(self, current: Mapping[str, JsonValue], hint: str = "") -> dict[str, JsonValue]:
        """Edit named constructor arguments without requiring a whole JSON document."""
        values = dict(current)
        if hint:
            self.ui.show(f"Constructor: {hint}")
        while True:
            options = {f"field:{key}": f"Edit {key} = {json.dumps(value)}" for key, value in values.items()}
            action = self.ui.select("Parameters", {**options, "add": "Add parameter", "done": "Done"})
            if action == "done":
                return values
            key = self.text("Parameter name") if action == "add" else action.removeprefix("field:")
            operation = self.ui.select("Parameter action", {"set": "Set value", "remove": "Remove parameter"})
            if operation == "remove":
                values.pop(key, None)
            else:
                values[key] = self.json_value(f"{key} (JSON value; quote strings)", values.get(key, 0))

    def component(self, message: str, entries: tuple[CatalogEntry, ...], current: str = "") -> str:
        """Select an installed component or explicitly enter a custom identifier."""
        options = {entry.name: f"{entry.name} — {entry.description}" for entry in entries}
        manual = "__manual__"
        selected = self.ui.select(
            message, {**options, manual: "Enter an identifier manually"}, current if current in options else None
        )
        return self.text(message, current) if selected == manual else selected

    @staticmethod
    def mapping(value: JsonValue) -> dict[str, JsonValue]:
        """Require a source mapping at a structured editing boundary."""
        if not isinstance(value, dict):
            raise ValueError("Expected a mapping")
        return value
