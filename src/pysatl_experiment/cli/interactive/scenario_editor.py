"""Compose explicit distribution-to-criteria associations interactively."""

from collections.abc import Callable

from pydantic import JsonValue

from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class ScenarioEditor:
    """Edit independent scenarios without creating a Cartesian product."""

    def __init__(self, fields: WizardFields, catalog: AbstractComponentCatalog) -> None:
        self.fields, self.catalog = fields, catalog

    def distribution(self, message: str, current: dict[str, JsonValue]) -> dict[str, JsonValue]:
        """Choose a generator and collect its named constructor arguments."""
        entries = self.catalog.generators()
        name = self.fields.component(message, entries, str(current.get("distribution_type", "")))
        hint = next((entry.parameters or "" for entry in entries if entry.name == name), "")
        parameters = current.get("distribution_params", {}) if current.get("distribution_type") == name else {}
        return {
            "distribution_type": name,
            "distribution_params": self.fields.parameters(self.fields.mapping(parameters), hint),
        }

    def edit(
        self, draft: ConfigurationDraft, hypothesis: Callable[[dict[str, JsonValue], "ScenarioEditor"], str]
    ) -> None:
        """Manage scenarios while delegating hypothesis semantics to the flow."""
        scenarios, fields = draft.items("scenarios"), self.fields
        while True:
            options = {
                str(index): f"Edit {fields.mapping(value).get('name', index)}" for index, value in enumerate(scenarios)
            }
            action = fields.ui.select("Scenarios", {**options, "add": "Add scenario", "done": "Back to sections"})
            if action == "done":
                draft.values["scenarios"] = scenarios
                return
            if action == "add":
                scenario: dict[str, JsonValue] = {}
            else:
                index = int(action)
                if fields.ui.select("Scenario action", {"edit": "Edit", "remove": "Remove"}) == "remove":
                    scenarios.pop(index)
                    continue
                scenario = fields.mapping(scenarios[index]).copy()
            scenario["name"] = fields.text("Scenario name", str(scenario.get("name", f"scenario_{len(scenarios) + 1}")))
            scenario["distribution"] = self.distribution(
                "Sample distribution", fields.mapping(scenario.get("distribution", {}))
            )
            family = hypothesis(scenario, self)
            scenario["criteria"] = self.criteria(scenario.get("criteria", []), family)
            if action == "add":
                scenarios.append(scenario)
            else:
                scenarios[int(action)] = scenario

    def criteria(self, current: JsonValue, hypothesis: str) -> list[JsonValue]:
        """Choose criterion codes and preserve parameters when revisiting a section."""
        fields = self.fields
        try:
            entries = self.catalog.criteria(hypothesis)
        except ValueError as error:
            fields.ui.show(f"No catalog for this hypothesis: {error}. Enter criterion codes manually.")
            entries = ()
        existing = [fields.mapping(value) for value in current] if isinstance(current, list) else []
        codes = list(dict.fromkeys(str(value["criterion_code"]) for value in existing))
        options = {entry.name: f"{entry.name} — {entry.description}" for entry in entries}
        options.update({code: code for code in codes if code not in options})
        selected = fields.ui.checkbox("Criteria (Space toggles, Enter continues)", options, codes) if options else []
        if fields.ui.select("Other criteria", {"done": "Continue", "manual": "Enter additional codes"}) == "manual":
            selected.extend(
                part.strip() for part in fields.text("Criterion codes (comma separated)").split(",") if part.strip()
            )
        result: list[JsonValue] = []
        for code in dict.fromkeys(selected):
            variants = [value for value in existing if value["criterion_code"] == code] or [{"criterion_code": code}]
            hint = next((entry.parameters or "" for entry in entries if entry.name == code), "")
            for value in variants:
                parameters = fields.parameters(fields.mapping(value.get("parameters", {})), hint)
                result.append({"criterion_code": code, "parameters": parameters})
        return result
