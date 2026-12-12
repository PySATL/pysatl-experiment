"""Arrow-key prompts backed by Questionary."""

import sys
from collections.abc import Mapping, Sequence
from typing import TypeVar

import click
from typing_extensions import override

from pysatl_experiment.cli.interactive.abstract_wizard_ui import AbstractWizardUI


AnswerT = TypeVar("AnswerT", str, list[str])


class QuestionaryWizardUI(AbstractWizardUI):
    """Keep terminal checks, cancellation, and library imports at the UI boundary."""

    @staticmethod
    def _check_terminal() -> None:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise click.UsageError(
                "Interactive initialization requires a terminal. "
                "Use init CONFIG --type KIND without --interactive for scripts."
            )

    @staticmethod
    def _answer(value: AnswerT | None) -> AnswerT:
        if value is None:
            raise click.Abort()
        return value

    @override
    def select(self, message: str, choices: Mapping[str, str], default: str | None = None) -> str:
        self._check_terminal()
        import questionary

        options = [questionary.Choice(label, value=key) for key, label in choices.items()]
        return self._answer(questionary.select(message, choices=options, default=default).ask())

    @override
    def checkbox(self, message: str, choices: Mapping[str, str], selected: Sequence[str] = ()) -> list[str]:
        self._check_terminal()
        import questionary

        options = [questionary.Choice(label, value=key, checked=key in selected) for key, label in choices.items()]
        return self._answer(questionary.checkbox(message, choices=options).ask())

    @override
    def text(self, message: str, default: str = "") -> str:
        self._check_terminal()
        import questionary

        return self._answer(questionary.text(message, default=default).ask())

    @override
    def show(self, message: str) -> None:
        click.echo(message)
