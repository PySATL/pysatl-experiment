# pysatl-experiment

[![PySATL CI](https://github.com/PySATL/pysatl-experiment/workflows/PySATL%20CI/badge.svg)](https://github.com/PySATL/pysatl-experiment/actions)
[![Coverage Status](https://coveralls.io/repos/github/PySATL/pysatl-experiment/badge.svg?branch=main)](https://coveralls.io/github/PySATL/pysatl-experiment?branch=main)
[![Documentation](https://readthedocs.org/projects/pysatl-experiment/badge)](https://pysatl-experiment.readthedocs.io)

Run reproducible experiments for statistical goodness-of-fit tests. PySATL reads
YAML or JSON configurations, saves results and run history in a database, and
builds HTML or PDF reports.

| Experiment | What it calculates |
| --- | --- |
| `critical_value` | Critical bounds for a test under a null distribution. |
| `power` | The proportion of rejections under a specified alternative. |
| `efficiency` | Hodges–Lehmann efficiency from saved power results or Bahadur efficiency directly. |
| `time_complexity` | The time needed to evaluate a test statistic across sample sizes. |
| `generation_only` | Labelled samples with fixed or randomly drawn distribution parameters. |

## Install from PyPI

Use Python 3.10, 3.11, or 3.12 in an activated virtual environment.
The default installation includes SQLite support.

```bash
python -m pip install pysatl-experiment
experiment --version
```

For PostgreSQL, install the optional driver with the package. Building the
driver from source requires a C compiler, Python headers, and PostgreSQL
development files including `pg_config`.

```bash
python -m pip install "pysatl-experiment[postgres]"
```

Use a fresh SQLite file or PostgreSQL schema for the first release. The first
run initializes [Alembic revision 0001_initial](docs/architecture.md#experiment-schema-version).
Pre-release experiment databases are unsupported and are never migrated.

## Run your first experiment

In a new working directory, create a configuration for a critical-value
experiment, run it, and inspect its history.

```bash
experiment init user_data/critical.yaml --type critical_value
experiment run user_data/critical.yaml --json
experiment runs list critical
```

The file name sets the experiment name to `critical`. The run returns an
execution ID, status, and report path. Open the HTML file in
`user_data/reports/` to see the critical values. The SQLite database is
`user_data/data/experiments.sqlite`. Relative paths resolve from the
configuration file's directory.

You can also run `python -m pysatl_experiment run user_data/critical.yaml`.
The starter uses `run_mode: reuse`, so a second run reuses completed calculations.
Use `experiment validate CONFIG` to check settings and `experiment plan CONFIG`
to inspect the work before running.

## Install from source

Clone the repository with Git, or download the
[source ZIP archive](https://github.com/PySATL/pysatl-experiment/archive/refs/heads/main.zip).

```bash
git clone https://github.com/PySATL/pysatl-experiment.git
cd pysatl-experiment
```

To download a specific version, add `--branch <tag-or-branch>` to `git clone`.
Install [Poetry](https://python-poetry.org/docs/#installation) and run the following commands.

```bash
poetry install --only main
poetry run experiment --help
```

For PostgreSQL support, install with `poetry install --only main --extras postgres`.
The [Docker guide](https://github.com/PySATL/pysatl-experiment/blob/main/docs/docker.md#postgresql) describes PostgreSQL connections
and the container's bundled driver.

When working from a checkout, prefix the CLI commands above with `poetry run`.

## Run with Docker Compose

For a guided example, follow the [three-step Docker quick start](https://github.com/PySATL/pysatl-experiment/blob/main/docs/docker.md#quick-start).
Use Docker Engine or Docker Desktop with the Compose plugin. Choose an image
below, then run the experiment from the directory containing the Compose file.

### Build the checked-out version

From the repository root, use the included [docker-compose.yml](https://github.com/PySATL/pysatl-experiment/blob/main/docker-compose.yml).
Build this way to try changes from a branch before they are released.

```bash
mkdir -p user_data
export PYSATL_EXPERIMENT_IMAGE=pysatl-experiment:local
docker compose build pysatl-experiment
docker compose run --rm pysatl-experiment --help
```

### Download a release image

Download [docker-compose.yml](https://raw.githubusercontent.com/PySATL/pysatl-experiment/main/docker-compose.yml)
into a new directory, then pull the image specified in the file.

```bash
mkdir -p pysatl-experiment/user_data
cd pysatl-experiment
curl -fLO https://raw.githubusercontent.com/PySATL/pysatl-experiment/main/docker-compose.yml
docker compose pull pysatl-experiment
docker compose run --rm pysatl-experiment --help
```

The default image is `pysatl/pysatl-experiment:latest`. To pin a release, set
`PYSATL_EXPERIMENT_IMAGE` in a `.env` file next to `docker-compose.yml` using a tag
from [Docker Hub](https://hub.docker.com/r/pysatl/pysatl-experiment/tags). If a
release image is unavailable, build the checked-out version. See the
[Compose pull reference](https://docs.docker.com/reference/cli/docker/compose/pull/).

### Run an experiment in Compose

```bash
docker compose run --rm pysatl-experiment init user_data/critical.yaml --type critical_value
docker compose run --rm pysatl-experiment run user_data/critical.yaml --json
docker compose run --rm pysatl-experiment runs list critical
```

The host's `user_data/` directory keeps the configuration, registry, database,
and reports between runs. It must be writable by the container user.
See the [Docker guide](https://github.com/PySATL/pysatl-experiment/blob/main/docs/docker.md#paths-and-persistence) for mount paths,
permissions, and persistent locks.

## Run the configuration examples

See the [example index](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/README.md) for supported configurations.

The critical-value and power examples share a database. Run them in this order
to prepare the calibration, evaluate power, and estimate efficiency.

```bash
poetry run experiment run experiment_example/configs/critical_values/normal_critical_value.yaml
poetry run experiment run experiment_example/configs/power/normal_power.yaml
poetry run experiment run experiment_example/configs/efficiency/normal_control_efficiency.yaml
```

The efficiency example uses the normal control scenario to demonstrate the
workflow. For timing experiments, see the
[time complexity example](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/time_complexity/normal_time_complexity.yaml).

## Documentation

- [Release notes](https://github.com/PySATL/pysatl-experiment/blob/main/CHANGELOG.md)
- [CLI commands and execution history](https://github.com/PySATL/pysatl-experiment/blob/main/docs/cli.md)
- [Configuration reference](https://github.com/PySATL/pysatl-experiment/blob/main/docs/configuration.md)
- [Experiment workflow](https://github.com/PySATL/pysatl-experiment/blob/main/docs/experiments.md)
- [Docker and PostgreSQL](https://github.com/PySATL/pysatl-experiment/blob/main/docs/docker.md)
- [Architecture](https://github.com/PySATL/pysatl-experiment/blob/main/docs/architecture.md)
- [Adding your own experiment type](https://github.com/PySATL/pysatl-experiment/blob/main/docs/custom_experiment.md)

## Development

```bash
poetry install --with dev
poetry run pytest
poetry run ruff check src/pysatl_experiment tests
```

See [CONTRIBUTING.md](https://github.com/PySATL/pysatl-experiment/blob/main/CONTRIBUTING.md).

## License

Copyright (c) 2023 PySATL Team

Licensed under the [Apache License, Version 2.0](https://github.com/PySATL/pysatl-experiment/blob/main/LICENSE).
