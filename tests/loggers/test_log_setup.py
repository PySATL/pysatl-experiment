"""Tests for logging configuration and setup."""

from copy import deepcopy
from unittest.mock import patch

from pysatl_experiment.loggers import LOGGING_CONFIG, setup_logging


def test_setup_logging_uses_default_config() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config)

    dict_config.assert_called_once_with(LOGGING_CONFIG)


def test_setup_logging_uses_config_log_config() -> None:
    custom_config = {
        "version": 1,
        "handlers": {},
        "root": {},
    }

    config = {
        "log_config": custom_config,
    }

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config)

    dict_config.assert_called_once_with(custom_config)


def test_setup_logging_adds_file_handler() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config, filename="test.log")

    passed_config = dict_config.call_args.args[0]

    assert "file" in passed_config["handlers"]

    file_handler = passed_config["handlers"]["file"]

    assert file_handler["class"] == "logging.handlers.RotatingFileHandler"
    assert file_handler["filename"] == "test.log"
    assert file_handler["formatter"] == "json"

    assert "file" in passed_config["root"]["handlers"]


def test_setup_logging_sets_handler_levels() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config, level="WARNING")

    passed_config = dict_config.call_args.args[0]

    for handler in passed_config["handlers"].values():
        assert handler["level"] == "WARNING"


def test_setup_logging_sets_level_for_console_and_file_handlers() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(
            config,
            level="ERROR",
            filename="test.log",
        )

    passed_config = dict_config.call_args.args[0]

    assert passed_config["handlers"]["console"]["level"] == "ERROR"
    assert passed_config["handlers"]["file"]["level"] == "ERROR"


def test_setup_logging_does_not_mutate_global_logging_config() -> None:
    original = deepcopy(LOGGING_CONFIG)

    with patch("logging.config.dictConfig"):
        setup_logging({}, filename="test.log")

    assert LOGGING_CONFIG == original
    assert "file" not in LOGGING_CONFIG["handlers"]


def test_setup_logging_keeps_existing_loggers_enabled() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config)

    passed_config = dict_config.call_args.args[0]

    assert passed_config["disable_existing_loggers"] is False


def test_setup_logging_sets_root_level() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config, level="DEBUG")

    passed_config = dict_config.call_args.args[0]

    assert passed_config["root"]["level"] == "DEBUG"


def test_setup_logging_quiets_noisy_third_party_loggers() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config, level="DEBUG")

    passed_config = dict_config.call_args.args[0]

    for noisy in ("matplotlib", "PIL", "numexpr"):
        assert passed_config["loggers"][noisy]["level"] == "WARNING"


def test_setup_logging_adds_file_handler_to_user_config() -> None:
    custom_config = {
        "version": 1,
        "handlers": {},
        "root": {},
    }

    config = {
        "log_config": custom_config,
    }

    with patch("logging.config.dictConfig") as dict_config:
        setup_logging(config, filename="test.log")

    passed_config = dict_config.call_args.args[0]

    assert "file" in passed_config["handlers"]
    assert passed_config["handlers"]["file"]["filename"] == "test.log"
    assert "file" in passed_config["root"]["handlers"]
    # A bare user config defines no formatters: the handler gets no explicit
    # formatter reference, so ``dictConfig`` applies the default formatter.
    assert "formatter" not in passed_config["handlers"]["file"]


def test_setup_logging_applies_notset_level() -> None:
    config: dict[str, str] = {}

    with patch("logging.config.dictConfig") as dict_config:
        # logging.NOTSET is zero and must not be treated as a missing level.
        setup_logging(config, level=0)

    passed_config = dict_config.call_args.args[0]

    assert passed_config["handlers"]["console"]["level"] == 0
    assert passed_config["root"]["level"] == 0
