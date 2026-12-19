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
| `efficiency` | A numerical Hodges–Lehmann estimate from saved power results. |
| `time_complexity` | The time needed to evaluate a test statistic across sample sizes. |
| `generation_only` | Labelled samples with fixed or randomly drawn distribution parameters. |

## Download and install

Clone the repository with Git, or download the
[source ZIP archive](https://github.com/PySATL/pysatl-experiment/archive/refs/heads/main.zip).

```bash
git clone https://github.com/PySATL/pysatl-experiment.git
cd pysatl-experiment
```

To download a specific version, add `--branch <tag-or-branch>` to `git clone`.
Use Python 3.10–3.12 and [Poetry](https://python-poetry.org/docs/#installation).

```bash
poetry install --only main
poetry run experiment --help
```

For PostgreSQL support, install with `poetry install --only main --extras postgres`.
The [Docker guide](docs/docker.md#postgresql) describes PostgreSQL connections
and the container's bundled driver.

## Run your first experiment

Create a starter configuration and run it from the repository root.

```bash
poetry run experiment init user_data/critical.yaml --type critical_value
poetry run experiment run user_data/critical.yaml --json
poetry run experiment runs list critical
```

The command returns an execution ID, a status, and the report path. The starter
writes the SQLite database to `user_data/data/experiments.sqlite` and an HTML report
under `user_data/reports/`. Relative paths in the configuration resolve from the
directory containing that file.

Use `experiment validate CONFIG` to check configuration values and
`experiment plan CONFIG` to inspect planned work before running. Each successful
run keeps its own report paths in the execution history. Set `run_mode: reuse`
to reuse completed work or `run_mode: overwrite` to recalculate the experiment.

## Run with Docker Compose

Use Docker Engine or Docker Desktop with the Compose plugin. Choose an image
below, then run the experiment from the directory containing the Compose file.

### Build the checked-out version

From the repository root, use the included [docker-compose.yml](docker-compose.yml).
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
See the [Docker guide](docs/docker.md#paths-and-persistence) for mount paths,
permissions, and persistent locks.

## Run the configuration examples

See the [example index](experiment_example/README.md) for supported configurations.
Historical configurations are isolated in
[experiment_example/legacy/](experiment_example/legacy/README.md) and cannot be run
with the current CLI.

The critical-value and power examples share a database. Run them in this order
to prepare the calibration, evaluate power, and estimate efficiency.

```bash
poetry run experiment run experiment_example/configs/critical_values/normal_critical_value.yaml
poetry run experiment run experiment_example/configs/power/normal_power.yaml
poetry run experiment run experiment_example/configs/efficiency/normal_control_efficiency.yaml
```

The efficiency example uses the normal control scenario to demonstrate the
workflow. For timing experiments, see the
[time complexity example](experiment_example/configs/time_complexity/normal_time_complexity.yaml).

## Documentation

- [CLI commands and execution history](docs/cli.md)
- [Configuration reference](docs/configuration.md)
- [Experiment workflow](docs/experiments.md)
- [Docker and PostgreSQL](docs/docker.md)
- [Architecture](docs/architecture.md)
- [Adding your own experiment type](docs/custom_experiment.md)

If you are upgrading from the previous CLI, recreate legacy configurations with
`experiment init` and review the database and report paths before running.

## Development

```bash
poetry install --with dev
poetry run pytest
poetry run ruff check src/pysatl_experiment tests
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE).
