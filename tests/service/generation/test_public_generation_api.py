"""Public generation helpers delegate without changing CLI or storage semantics."""

import importlib
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pysatl_experiment.persistence.models import LabelledSample


def test_run_generation_uses_loaded_config_and_explicit_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Python entry point follows the registered generation command."""
    module = importlib.import_module("pysatl_experiment.generation.run_generation")
    loader = MagicMock()
    loaded = MagicMock()
    loader.load.return_value = loaded
    loader_type = MagicMock(return_value=loader)
    command = MagicMock()
    expected = MagicMock()
    command.run.return_value = expected
    factory = MagicMock()
    factory.create.return_value = {"generation_only": command}
    factory_type = MagicMock(return_value=factory)
    registry = Path("isolated-registry.sqlite")
    monkeypatch.setattr(module, "ConfigLoader", loader_type)
    monkeypatch.setattr(module, "ExperimentCommandFactory", factory_type)
    result = module.run_generation("config.yaml", registry_path=registry)
    assert result is expected
    loader.load.assert_called_once_with("config.yaml")
    factory_type.assert_called_once_with(registry)
    factory.create.assert_called_once_with()
    command.run.assert_called_once_with(loaded)


def test_iter_labelled_samples_uses_configured_storage_and_batching(monkeypatch: pytest.MonkeyPatch) -> None:
    """The iterator resolves one configured provider and closes its sample service."""
    module = importlib.import_module("pysatl_experiment.generation.iter_labelled_samples")
    provider = MagicMock()
    parser = MagicMock()
    provider.create_config_parser.return_value = parser
    settings = MagicMock()
    config_service = MagicMock()
    config_service.load.return_value = settings
    config_service_type = MagicMock(return_value=config_service)
    sample = MagicMock(spec=LabelledSample)
    sample_service = MagicMock()
    sample_service.iter_samples.return_value = iter([sample])
    provider.open_samples.return_value.__enter__.return_value = sample_service
    provider_type = MagicMock(return_value=provider)
    monkeypatch.setattr(module, "GenerationOnlyExperimentProvider", provider_type)
    monkeypatch.setattr(module, "ExperimentConfigService", config_service_type)
    result = list(module.iter_labelled_samples("config.yaml", sample_size=16, batch_size=7))
    assert result == [sample]
    provider_type.assert_called_once_with()
    provider.create_config_parser.assert_called_once_with()
    config_service_type.assert_called_once_with(parser)
    config_service.load.assert_called_once_with("config.yaml")
    provider.open_samples.assert_called_once_with(settings)
    sample_service.iter_samples.assert_called_once_with(settings, sample_size=16, batch_size=7)
    provider.open_samples.return_value.__exit__.assert_called_once()


def test_statistics_compatibility_module_reexports_shared_reader() -> None:
    """The legacy import location resolves to the same reusable implementation."""
    generation_module = importlib.import_module("pysatl_experiment.service.generation.generated_sample_reader")
    compatibility_module = importlib.import_module("pysatl_experiment.service.statistics.generated_sample_reader")
    assert compatibility_module.GeneratedSampleReader is generation_module.GeneratedSampleReader
    assert compatibility_module.__all__ == ["GeneratedSampleReader"]
