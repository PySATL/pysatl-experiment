"""Shared dialogs composed by the built-in experiment flows."""

from pydantic import JsonValue

from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.configuration_draft import ConfigurationDraft


class SharedConfigurationSections:
    """Edit common source sections without requiring them for future experiments."""

    def __init__(self, fields: WizardFields, catalog: AbstractComponentCatalog) -> None:
        self.fields, self.catalog = fields, catalog

    def general(self, draft: ConfigurationDraft) -> None:
        """Collect experiment identity and file-relative storage settings."""
        values, fields = draft.values, self.fields
        values["experiment_name"] = fields.text("Experiment name", str(values["experiment_name"]))
        fields.ui.show("Relative SQLite paths are resolved from the configuration directory.")
        values["storage_connection"] = fields.text("Storage URL", str(values["storage_connection"]))
        values["run_mode"] = fields.ui.select(
            "Repeated runs",
            {"reuse": "Reuse saved data", "overwrite": "Overwrite experiment data on run"},
            str(values["run_mode"]),
        )

    def generation(self, draft: ConfigurationDraft) -> None:
        """Collect sample generation settings and optional processing limits."""
        values, fields = draft.mapping("generate"), self.fields
        values["seed"] = fields.integer("Random seed", int(str(values.get("seed", 42))), minimum=0)
        values["samples_count"] = fields.integer("Samples per scenario and size", int(str(values["samples_count"])))

        def sizes(text: str) -> list[JsonValue]:
            result = [int(part.strip()) for part in text.split(",")]
            if any(value < 1 for value in result) or len(result) != len(set(result)):
                raise ValueError("Sample sizes must be positive and unique")
            return list(result)

        current = values["sample_sizes"]
        if not isinstance(current, list):
            raise ValueError("Sample sizes must be a list")
        values["sample_sizes"] = fields.converted("Sample sizes (comma separated)", ", ".join(map(str, current)), sizes)
        if (
            fields.ui.select(
                "Generation options", {"done": "Use current defaults", "advanced": "Edit batch and workers"}
            )
            == "advanced"
        ):
            values["write_batch_size"] = fields.integer(
                "Write batch size", int(str(values.get("write_batch_size", 1000)))
            )
            values["parallel_workers"] = fields.integer(
                "Generation workers", int(str(values.get("parallel_workers", 1)))
            )
        draft.values["generate"] = values

    def reports(self, draft: ConfigurationDraft) -> None:
        """Add, edit, and remove any number of report definitions."""
        reports, fields = draft.items("reports"), self.fields
        while True:
            options = {str(index): f"Edit report {index + 1}" for index in range(len(reports))}
            action = fields.ui.select("Reports", {**options, "add": "Add report", "done": "Back to sections"})
            if action == "done":
                draft.values["reports"] = reports
                return
            if action == "add":
                report: dict[str, JsonValue] = {}
            else:
                index = int(action)
                if fields.ui.select("Report action", {"edit": "Edit", "remove": "Remove"}) == "remove":
                    reports.pop(index)
                    continue
                report = fields.mapping(reports[index]).copy()
            source = fields.ui.select(
                "Template source",
                {"bundled": "Bundled template", "custom": "Custom template file"},
                "custom" if "template_path" in report else "bundled",
            )
            report.pop("template_path" if source == "bundled" else "template", None)
            if source == "bundled":
                report["template"] = fields.component(
                    "Report template", self.catalog.templates(), str(report.get("template", ""))
                )
            else:
                report["template_path"] = fields.text(
                    "Template path (relative to config)", str(report.get("template_path", ""))
                )
            report["results_path"] = fields.text(
                "Results directory (relative to config)", str(report.get("results_path", "reports"))
            )
            report["output_format"] = fields.ui.select(
                "Output format", {"html": "HTML", "pdf": "PDF"}, str(report.get("output_format", "html"))
            )
            report["report_mode"] = fields.ui.select(
                "Charts",
                {"with-chart": "Include charts", "without-chart": "Without charts"},
                str(report.get("report_mode", "with-chart")),
            )
            if action == "add":
                reports.append(report)
            else:
                reports[int(action)] = report
