"""CLI command for creating experiments."""

from click import BadParameter, argument, command, echo

from pysatl_experiment.configuration.defaults import default_experiment_settings
from pysatl_experiment.utils.experiment_utils import (
    is_experiment_exists,
    normalize_experiment_name,
    save_experiment_data,
)


@command()
@argument("name")
def create(name: str) -> None:
    """
    Create a new experiment with the given name.

    Parameters
    ----------
    name : str
        Experiment name. The ``.json`` extension is optional.

    Raises
    ------
    click.BadParameter
        If an experiment with the same name already exists.

    Notes
    -----
    The command creates an experiment configuration file with
    default settings.
    """
    name = normalize_experiment_name(name)

    experiment_exists = is_experiment_exists(name)
    if experiment_exists:
        raise BadParameter(f"Experiment with name {name} already exists.")

    experiment_data = {
        "name": name,
        "config": default_experiment_settings(),
    }

    save_experiment_data(name, experiment_data)

    echo(f"Experiment with name '{name}' was created successfully.")
