"""Interactive creation, provider extension, navigation, and cancellation behavior."""

import json
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest.mock import NonCallableMock, create_autospec

import click
import pytest
from click.testing import CliRunner
from typing_extensions import override

from pysatl_experiment.cli import create_cli
from pysatl_experiment.cli.interactive import AbstractConfigurationFlow, AbstractWizardUI, QuestionaryWizardUI
from pysatl_experiment.cli.interactive.wizard_fields import WizardFields
from pysatl_experiment.factory import CLIApplicationFactory, ExperimentProviderRegistry
from pysatl_experiment.factory.provider import CriticalValueExperimentProvider
from pysatl_experiment.service import AbstractComponentCatalog
from pysatl_experiment.types.configuration import CatalogEntry, ConfigurationDraft, PowerExperimentConfig, RawConfig


REVIEW = "Review configuration — choose a section to change"


class ScriptedUI(AbstractWizardUI):
    """Supply deterministic answers while checking choice validity and defaults."""

    def __init__(self, answers: Mapping[str, Sequence[str]] | None = None) -> None:
        self.answers = defaultdict(deque, {key: deque(values) for key, values in (answers or {}).items()})
        self.messages: list[str] = []
        self.defaults: dict[str, list[str]] = defaultdict(list)

    @override
    def select(self, message: str, choices: Mapping[str, str], default: str | None = None) -> str:
        self.messages.append(message)
        if self.answers[message]:
            answer = self.answers[message].popleft()
        elif message == REVIEW:
            answer = "save"
        elif "done" in choices:
            answer = "done"
        else:
            answer = default or next(iter(choices))
        assert answer in choices, (message, answer, choices)
        return answer

    @override
    def checkbox(self, message: str, choices: Mapping[str, str], selected: Sequence[str] = ()) -> list[str]:
        self.messages.append(message)
        return list(selected) or list(choices)[:1]

    @override
    def text(self, message: str, default: str = "") -> str:
        self.defaults[message].append(default)
        return self.answers[message].popleft() if self.answers[message] else default

    @override
    def show(self, message: str) -> None:
        self.messages.append(message)


@pytest.fixture
def catalog() -> AbstractComponentCatalog:
    result = create_autospec(AbstractComponentCatalog, instance=True)
    result.generators.return_value = (CatalogEntry("normal"), CatalogEntry("uniform"))
    result.criteria.return_value = (CatalogEntry("SW"),)
    result.templates.return_value = (CatalogEntry("tc_template"), CatalogEntry("power_template"))
    return result


@pytest.mark.parametrize("kind", ["time_complexity", "critical_value", "power", "efficiency", "generation_only"])
@pytest.mark.parametrize("suffix", [".json", ".yaml"])
def test_wizard_selects_kind_and_creates_valid_config_without_storage(
    tmp_path: Path, catalog: AbstractComponentCatalog, kind: str, suffix: str
) -> None:
    ui = ScriptedUI({"Experiment type": [kind], "Experiment name": ["chosen"]})
    factory = CLIApplicationFactory(wizard_ui=ui, catalog=catalog)
    source = tmp_path / "configs" / f"experiment{suffix}"
    command = create_cli(factory.create)
    result = CliRunner().invoke(
        command, ["--registry", str(tmp_path / "registry.sqlite"), "init", str(source), "--interactive"]
    )
    assert result.exit_code == 0, result.output
    config = factory.create(tmp_path / "registry.sqlite").configuration.validate(source)
    assert config.experiment_name == "chosen" and config.kind == kind
    assert set(tmp_path.iterdir()) == {source.parent}
    assert set(source.parent.iterdir()) == {source}


def test_revisiting_sections_preserves_answers_and_preview_keeps_relative_paths(
    tmp_path: Path, catalog: AbstractComponentCatalog
) -> None:
    ui = ScriptedUI({"Experiment name": ["first", "second"], REVIEW: ["preview", "section:general", "save"]})
    source = tmp_path / "experiment.json"
    application = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert application.wizard is not None
    application.wizard.create(source, "power")
    raw = json.loads(source.read_text())
    assert raw["experiment_name"] == "second"
    assert ui.defaults["Experiment name"] == ["experiment", "first"]
    assert raw["storage_connection"] == "sqlite:///data/experiments.sqlite"
    assert raw["reports"][0]["results_path"] == "reports"
    assert any('"experiment_name": "first"' in message for message in ui.messages)
    validated = application.configuration.validate(source)
    assert isinstance(validated, PowerExperimentConfig)
    assert str(source.parent / "data/experiments.sqlite") in validated.storage_connection
    assert validated.reports[0].results_path == source.parent / "reports"


def test_invalid_document_returns_to_sections_and_can_be_corrected(
    tmp_path: Path, catalog: AbstractComponentCatalog
) -> None:
    ui = ScriptedUI(
        {
            "Scenarios": ["0", "done", "0", "done"],
            "Scenario name": ["bad", "fixed"],
            "Storage URL": ["", "sqlite:///data/experiments.sqlite"],
            REVIEW: ["save", "section:scenarios", "save"],
        }
    )

    # An empty criterion selection creates a structurally invalid scenario once.
    class EmptyOnceUI(ScriptedUI):
        @override
        def checkbox(self, message: str, choices: Mapping[str, str], selected: Sequence[str] = ()) -> list[str]:
            if not hasattr(self, "visited"):
                self.visited = True
                return []
            return ["SW"]

    failing = EmptyOnceUI({key: list(values) for key, values in ui.answers.items()})
    source = tmp_path / "experiment.json"
    app = CLIApplicationFactory(wizard_ui=failing, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    app.wizard.create(source, "critical_value")
    assert json.loads(source.read_text())["scenarios"][0]["name"] == "fixed"
    assert any("Configuration is invalid" in message for message in failing.messages)
    assert set(tmp_path.iterdir()) == {source}


@pytest.mark.parametrize("action", ["cancel", "interrupt"])
def test_cancel_never_creates_file_or_output_directory(
    tmp_path: Path, catalog: AbstractComponentCatalog, action: str
) -> None:
    class CancellingUI(ScriptedUI):
        @override
        def text(self, message: str, default: str = "") -> str:
            if action == "interrupt":
                raise click.Abort()
            return super().text(message, default)

    ui = CancellingUI({REVIEW: ["cancel"]})
    source = tmp_path / "new" / "experiment.yaml"
    app = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    with pytest.raises(click.Abort):
        app.wizard.create(source, "power")
    assert not tuple(tmp_path.iterdir())


def test_power_scenario_separates_null_from_alternative(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    ui = ScriptedUI(
        {"Scenarios": ["0", "done"], "Sample distribution": ["uniform"], "Null hypothesis distribution": ["normal"]}
    )
    source = tmp_path / "power.json"
    app = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    app.wizard.create(source, "power")
    scenario = json.loads(source.read_text())["scenarios"][0]
    assert scenario["distribution"]["distribution_type"] == "uniform"
    assert scenario["hypothesis"]["distribution_type"] == "normal"
    assert isinstance(catalog, NonCallableMock)
    catalog.criteria.assert_called_once_with("normal")


def test_scenarios_keep_their_own_distribution_and_criteria(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    ui = ScriptedUI({"Scenarios": ["add", "done"], "Scenario name": ["second"], "Sample distribution": ["uniform"]})
    source = tmp_path / "timing.json"
    app = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    app.wizard.create(source, "time_complexity")
    scenarios = json.loads(source.read_text())["scenarios"]
    assert [item["distribution"]["distribution_type"] for item in scenarios] == ["normal", "uniform"]
    assert all(
        item["criteria"] == [{"criterion_code": "SW", "parameters": {}}]
        or item["criteria"] == [{"criterion_code": "SW"}]
        for item in scenarios
    )


def test_timing_modes_set_and_clear_calibration_target(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    ui = ScriptedUI({"Measurement mode": ["calibrated_loop", "single_call"], REVIEW: ["section:execution", "save"]})
    source = tmp_path / "timing.json"
    app = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    app.wizard.create(source, "time_complexity")
    measurement = json.loads(source.read_text())["execute"]["measurement"]
    assert measurement["mode"] == "single_call" and measurement["target_block_duration_ms"] is None


def test_reports_support_multiple_templates_custom_paths_and_removal(
    tmp_path: Path, catalog: AbstractComponentCatalog
) -> None:
    template = tmp_path / "custom.html"
    template.write_text("<p>Report</p>")
    ui = ScriptedUI(
        {
            "Reports": ["add", "add", "0", "done"],
            "Template source": ["bundled", "custom"],
            "Report template": ["tc_template"],
            "Template path (relative to config)": ["custom.html"],
            "Report action": ["remove"],
        }
    )
    source = tmp_path / "timing.json"
    app = CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    app.wizard.create(source, "time_complexity")
    reports = json.loads(source.read_text())["reports"]
    assert len(reports) == 2
    assert reports[0]["template"] == "tc_template" and "template_path" not in reports[0]
    assert reports[1]["template_path"] == "custom.html" and "template" not in reports[1]


def test_bad_numeric_and_json_answers_retry_locally() -> None:
    ui = ScriptedUI({"Count": ["zero", "0", "3"], "Parameter": ["bad json", '{"x": [1]}']})
    fields = WizardFields(ui)
    assert fields.integer("Count", 1) == 3
    assert fields.json_value("Parameter", {}) == {"x": [1]}
    assert len(ui.messages) == 3


def test_draft_snapshots_are_independent() -> None:
    draft = ConfigurationDraft(RawConfig({"custom": {"values": [1, 2]}}))
    edited = draft.snapshot()
    edited.values["custom"] = {"values": [3]}
    assert draft.to_raw().to_dict() == {"custom": {"values": [1, 2]}}


def test_existing_file_and_noninteractive_missing_type_fail_before_prompts(
    tmp_path: Path, catalog: AbstractComponentCatalog
) -> None:
    source = tmp_path / "existing.yaml"
    source.write_text("original")
    ui = ScriptedUI()
    command = create_cli(CLIApplicationFactory(wizard_ui=ui, catalog=catalog).create)
    result = CliRunner().invoke(command, ["init", str(source), "--type", "power", "--interactive"])
    assert result.exit_code != 0
    assert source.read_text() == "original" and not ui.messages
    result = CliRunner().invoke(command, ["init", str(tmp_path / "missing.yaml")])
    assert result.exit_code != 0 and "--type is required" in result.output


def test_real_adapter_rejects_nonterminal_input(tmp_path: Path) -> None:
    result = CliRunner().invoke(create_cli(), ["init", str(tmp_path / "config.yaml"), "--interactive"])
    assert result.exit_code != 0 and "requires a terminal" in result.output
    assert not tuple(tmp_path.iterdir())


def test_questionary_adapter_maps_cancellation_to_abort(monkeypatch: pytest.MonkeyPatch) -> None:
    import questionary

    monkeypatch.setattr(
        QuestionaryWizardUI, "_check_terminal", staticmethod(create_autospec(QuestionaryWizardUI._check_terminal))
    )
    prompt = create_autospec(questionary.Question, instance=True)
    prompt.ask.return_value = None
    monkeypatch.setattr(questionary, "text", create_autospec(questionary.text, return_value=prompt))
    with pytest.raises(click.Abort):
        QuestionaryWizardUI().text("Name")


class CustomFlow(AbstractConfigurationFlow):
    @property
    @override
    def sections(self) -> Mapping[str, str]:
        return {"own": "Custom settings"}

    @override
    def edit(
        self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
    ) -> None:
        draft.values["experiment_name"] = "custom_flow"


class CustomDialogProvider(CriticalValueExperimentProvider):
    @override
    def create_configuration_flow(self) -> AbstractConfigurationFlow:
        return CustomFlow()


def test_provider_can_replace_complete_dialog_shape(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    ui = ScriptedUI()
    factory = CLIApplicationFactory(
        providers=ExperimentProviderRegistry([CustomDialogProvider()]), wizard_ui=ui, catalog=catalog
    )
    app = factory.create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    source = tmp_path / "custom.json"
    app.wizard.create(source)
    assert json.loads(source.read_text())["experiment_name"] == "custom_flow"
    assert "Scenarios" not in ui.messages


def test_wizard_uses_registered_file_format(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    from pysatl_experiment.service.configuration import ConfigDocumentWriter, ConfigLoader, JsonConfigReader

    def render(raw: RawConfig) -> str:
        return json.dumps(raw.to_dict())

    ui = ScriptedUI()
    factory = CLIApplicationFactory(
        wizard_ui=ui,
        catalog=catalog,
        loader=ConfigLoader({".custom": JsonConfigReader()}),
        writer=ConfigDocumentWriter({".custom": render}),
    )
    app = factory.create(tmp_path / "registry.sqlite")
    source = tmp_path / "example.custom"
    assert app.wizard is not None
    app.wizard.create(source, "power")
    assert app.configuration.validate(source).experiment_name == "example"
    assert set(tmp_path.iterdir()) == {source}


def test_arbitrary_experiment_schema_and_section_names_are_supported(
    tmp_path: Path, catalog: AbstractComponentCatalog
) -> None:
    from pysatl_experiment.factory.provider import AbstractExperimentProvider
    from pysatl_experiment.service import AbstractExperimentCommandHandler
    from pysatl_experiment.types.configuration import AbstractExperimentConfig, LoadedConfig

    class CustomConfig(AbstractExperimentConfig):
        payload: list[int]

        @property
        @override
        def kind(self) -> str:
            return self.experiment_type

    class PayloadFlow(CustomFlow):
        @property
        @override
        def sections(self) -> Mapping[str, str]:
            return {"save": "Payload"}

        @override
        def edit(
            self, section: str, draft: ConfigurationDraft, ui: AbstractWizardUI, catalog: AbstractComponentCatalog
        ) -> None:
            draft.values["payload"] = [3, 4]

    def validate(loaded: LoadedConfig) -> CustomConfig:
        return CustomConfig.model_validate(loaded.raw.to_dict())

    handler = create_autospec(AbstractExperimentCommandHandler, instance=True)
    handler.draft.return_value = RawConfig({"experiment_type": "custom", "experiment_name": "example", "payload": [1]})
    handler.validate.side_effect = validate
    provider = create_autospec(AbstractExperimentProvider, instance=True)
    provider.kind = "custom"
    provider.create_command_handler.return_value = handler
    provider.create_configuration_flow.return_value = PayloadFlow()
    ui = ScriptedUI({REVIEW: ["section:save", "save"]})
    factory = CLIApplicationFactory(providers=ExperimentProviderRegistry([provider]), wizard_ui=ui, catalog=catalog)
    app = factory.create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    source = tmp_path / "custom.json"
    app.wizard.create(source)
    assert json.loads(source.read_text()) == {
        "experiment_type": "custom",
        "experiment_name": "example",
        "payload": [3, 4],
    }
    handler.run.assert_not_called()
    handler.plan.assert_not_called()
    assert set(tmp_path.iterdir()) == {source}


def test_provider_without_dialog_gets_actionable_error(tmp_path: Path, catalog: AbstractComponentCatalog) -> None:
    from pysatl_experiment.factory.provider import AbstractExperimentProvider

    provider = create_autospec(AbstractExperimentProvider, instance=True)
    provider.kind = "custom"
    provider.create_configuration_flow.return_value = None
    app = CLIApplicationFactory(
        providers=ExperimentProviderRegistry([provider]), wizard_ui=ScriptedUI(), catalog=catalog
    ).create(tmp_path / "registry.sqlite")
    assert app.wizard is not None
    with pytest.raises(ValueError, match="use init --type custom"):
        app.wizard.create(tmp_path / "example.yaml", "custom")
    assert not tuple(tmp_path.iterdir())


def test_efficiency_wizard_switches_sources(catalog: AbstractComponentCatalog) -> None:
    from pysatl_experiment.cli.interactive.flows.efficiency_configuration_flow import EfficiencyConfigurationFlow
    from pysatl_experiment.types.configuration.efficiency_experiment_config import EfficiencyExperimentConfig

    draft = ConfigurationDraft(
        RawConfig(
            {
                "experiment_name": "demo",
                "experiment_type": "efficiency",
                "scenario": "old",
                "power_experiment": "source",
                "measure": "hl",
                "storage_connection": "sqlite:///demo.sqlite",
                "significance_levels": ["0.05"],
            }
        )
    )
    flow = EfficiencyConfigurationFlow()
    ui = ScriptedUI({"Measure": ["bahadur", "hl"], "Alternative distribution": ["uniform"]})
    flow.edit("source", draft, ui, catalog)
    config = EfficiencyExperimentConfig.model_validate(draft.values)
    assert not isinstance(config.scenario, str)
    assert config.scenario.distribution.distribution_type == "uniform"
    assert config.sample_sizes == list(range(1000, 10001, 1000))
    assert "power_experiment" not in draft.values
    flow.edit("source", draft, ui, catalog)
    assert EfficiencyExperimentConfig.model_validate(draft.values).measure == "hl"
