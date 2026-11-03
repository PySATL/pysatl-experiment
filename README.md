# statistic-test

See the [CLI guide](docs/cli.md) for configuration initialization, validation,
read-only planning, registered experiments, execution history, and catalogs.

To add an experiment kind, follow the [complete custom experiment tutorial](docs/custom_experiment.md)
and run the [integer-sum example](experiment_example/custom_experiment/integer_sum.py).

> Only configurations for the current `pysatl_experiment` architecture are supported.
> Run them with `poetry run experiment run CONFIG`. The previous implementation
> and its tests are available in Git history; the old package and CLI are not shipped.
> Legacy configuration compatibility and automatic conversion are not provided.
> Default checks target the current package and `tests`.


## New time complexity runner

```bash
poetry install
poetry run experiment run experiment_example/configs/time_complexity/normal_time_complexity.yaml
# Equivalent entry point:
poetry run python -m pysatl_experiment run path/to/config.yaml
```

Для PostgreSQL установите extra: `poetry install --extras postgres` или
`pip install 'pysatl-experiment[postgres]'`. Драйвер `psycopg2` собирается
из исходников: нужны компилятор, заголовки Python и libpq (`libpq-dev` в Debian).
При запуске нужна библиотека libpq (`libpq5`). Официальный Docker-образ уже
включает драйвер и libpq; PostgreSQL запускается отдельно, его URL задаётся
в конфигурации эксперимента.


Each configured report fills an HTML template, optionally with an embedded chart.
Set `output_format: pdf` to convert temporary rendered HTML into PDF; only the
PDF is saved. The supplied example generates PDF. Reuse
mode preserves completed samples and measurements; overwrite explicitly deletes
the selected experiment's stored data before recomputation. Relative storage,
template, and output paths are based on the configuration directory.
Report files use `NAME-REPORT_ID.html` (or `.pdf`) in the configured results
directory. `REPORT_ID` is a 20-character hash of the execution identifier,
experiment name, template path, and report mode. Each accepted run, including reuse and overwrite, writes its own artifacts;
previous execution-history paths continue to refer to the original files.

`--environment-id ID` supplies an explicit timing environment identity; without
it, the runtime records a stable description of host, OS, processor, and Python.
Use a new identity when relevant execution conditions change. Other experiment
kinds can register their own lifecycle handlers; the new CLI currently registers
time complexity, critical values and power. Docker uses the same `experiment` CLI by default.


## Critical values with the library catalog

```bash
poetry run python -m pysatl_experiment run experiment_example/configs/critical_values/normal_critical_value.yaml
```

The example generates null samples and delegates statistic evaluation to criterion.
`pysatl-criterion` receives these prepared statistics, saves the accepted source,
calculates critical bounds for all requested levels, and archives the result.
The JSON file with the same singular filename contains identical settings.

The experiment stores only references to immutable library calculations. Reports
read these saved results, including the actual source identifier and count.
The shared catalog retains an equal-count or larger source; bounds are calculated
from that accepted source. Overwrite and deletion preserve the library catalog
and archived calculations. `execute.catalog_max_statistics` explicitly bounds
the library's whole-array operation (default 100000).


[![Freqtrade CI](https://github.com/PySATL/pysatl-experiment/workflows/PySATL%20CI/badge.svg)](https://github.com/PySATL/pysatl-experiment/actions)
[![Coverage Status](https://coveralls.io/repos/github/PySATL/pysatl-experiment/badge.svg?branch=main)](https://coveralls.io/github/PySATL/pysatl-experiment?branch=main)
[![Documentation](https://readthedocs.org/projects/pysatl-experiment/badge)](https://pysatl-experiment.readthedocs.io)

This is a test framework for goodness-of-fit statistic tests.

## Architecture

The new CLI reserves an experiment name for its kind, configuration file, and
database. To permanently remove a registered experiment, run
`poetry run experiment delete NAME` and confirm the displayed target. For a
configuration created before the registry was introduced, first run
`poetry run experiment register CONFIG`. See
[experiment identity and deletion](docs/configuration.md#experiment-identity-and-permanent-deletion).

The package separates configuration, experiment orchestration, sample processing,
storage contracts, and SQLAlchemy implementations. See [project structure and
module responsibilities](docs/architecture.md).

### Experiment architecture

![PYSATL architecture](pysatl_flow.png "PYSATL architecture")

## Default components

### Generators

### Storages
SQLAlchemy implementations live in `persistence/sqlalchemy`:

- `AlchemyRandomValuesStorage` — experiment-owned samples.
- `AlchemyExperimentStorage` — configuration signatures and run progress.
- `AlchemyPowerStorage` — power estimates.
- `AlchemyTimeComplexityStorage` — timing measurements.

Storage contracts live in `persistence/contracts`; records and queries live in
`persistence/models`. Critical value distributions use the implementation from
`pysatl-criterion`.

### Workers

PowerCalculationWorker - calculates goodness-of-fit test power

### Report builders

### Weibull distribution

| №  | Test                                           | Status |
|----|------------------------------------------------|--------|
| 1  | Anderson–Darling                               | Done   |
| 2  | Chi square                                     | Done   |
| 3  | Kolmogorov–Smirnov                             | Done   |
| 4  | Lilliefors                                     | Done   |
| 5  | Cramér–von Mises                               | Done   |
| 6  | Min-Toshiyuki                                  | Done   |
| 7  | Smith and Brian                                | Done   |
| 8  | Ozturk and Korukoglu                           | Done   |
| 9  | Tiku-Singh                                     | Done   |
| 10 | Lockhart-O'Reilly-Stephens                     | Done   |
| 11 | Mann-Scheuer-Fertig                            | Done   |
| 12 | Evans, Johnson and Green                       | Done   |
| 13 | Skewness                                       | Done   |
| 14 | Kurtosis                                       | Done   |
| 15 | Statistic based on stabilized probability plot | Done   |
| 16 | Test statistic of Shapiro Wilk                 | Done   |

### Exponential distribution

| Test                 | Second Header |
|----------------------|---------------|
| Ozturk and Korukoglu | Content Cell  |
| Jackson              | Content Cell  |
| Lewis                | Content Cell  |

### Normal distribution

| Test               | Second Header |
|--------------------|---------------|
| Anderson–Darling   | Content Cell  |
| Kolmogorov–Smirnov | Content Cell  |
| Chi square         | Content Cell  |
| skewness           | Content Cell  |
| kurtosis           | Content Cell  |

## Configuration

### Configuration example

### Installation

```bash
git clone https://github.com/PySATL/pysatl-experiment
cd pysatl-experiment
git submodule add https://github.com/PySATL/pysatl-criterion.git pysatl_criterion
git submodule update --init --recursive
```

Install dependencies:

```bash
poetry install
```

### Development

Install requirements

```bash
poetry install --with dev
```

### Pre-commit

Install pre-commit hooks:

```shell
poetry run pre-commit install
```

Starting manually:

```shell
poetry run pre-commit run --all-files --color always --verbose --show-diff-on-failure
```

### Quick Start example

```bash
poetry run experiment init user_data/critical.yaml --type critical_value
# Review and edit user_data/critical.yaml before running.
poetry run experiment validate user_data/critical.yaml
poetry run experiment plan user_data/critical.yaml
poetry run experiment run user_data/critical.yaml
```

Create the configuration interactively instead:

```bash
poetry run experiment init user_data/experiment.yaml --interactive
```

Select the experiment type with arrow keys, configure generation and scenarios,
choose criteria with Space, and configure calculation settings and reports.
The final menu lets you revisit sections, preview the file, and validate before
saving. Power experiments ask separately for the null and alternative
distributions. Relative paths stay relative to the configuration file.
Cancel or Ctrl+C exits without saving; an interactive terminal is required.
For scripts, use `init CONFIG --type KIND` without `--interactive`.

See the [CLI guide](docs/cli.md#create-and-edit-configurations) for the full
wizard controls and all commands.


## Power experiments

```bash
# Prepare the shared null calibration first:
poetry run experiment run experiment_example/configs/critical_values/normal_critical_value.yaml
poetry run experiment run experiment_example/configs/power/normal_power_current.yaml
```

The power example uses the same catalog database as the critical-value example.
It compares normal control samples and uniform alternatives against normality
criteria SW and AD. The example uses 200 simulations for a quick demonstration;
use substantially larger independent calibration and power samples for analysis.
The legacy `normal_power.json` is retained for reference and is unsupported.

Each scenario explicitly separates `hypothesis` (a null distribution descriptor)
from `distribution` (the alternative sample generator). Criterion parameters
remain in `criteria`. Saved samples and completed power aggregates are reused;
intermediate scalar statistics are not stored by experiment.

After generation, the single power computation step resolves bounds through
the cached criterion chain and saves immutable experiment-owned calibration snapshots.
`execute.calibration_min_samples` sets the minimum source count;
`execute.catalog_max_statistics` caps decoded source arrays. Unsuitable existing
sources are errors. An absent source is generated by library Monte Carlo using
`calibration_min_samples` simulations, saved, and used to cache bounds. This step may
write the library cache; planning never does. Native library quantile calculations
preserve repeated statistic values.

`reuse` preserves frozen calibration even after catalog updates, and resumes
missing samples and power aggregates. Increasing the required calibration count
beyond a saved snapshot fails explicitly; use `overwrite` to adopt a new source.
Overwrite removes only this experiment's samples, calibration snapshots
and aggregates, leaving the shared catalog and other experiments intact.
Concurrent mutation/overwrite of the same experiment is not supported.

Power is the fraction of statistics strictly outside the frozen bounds; equality
is accepted. Results store rejection counts for exact sample ranges and calibration
identities. Interrupted aggregation restarts the affected aggregate from saved
samples and evaluates the criterion again. Completed aggregates are reused. The PDF
contains a chart, counts, power, conditional 95% Wilson intervals and calibration
details. These intervals do not include uncertainty in the estimated critical bounds.
Only the PDF is retained by the supplied HTML report template.

### Durable experiment results

All three experiment kinds save computation results in the database before
reporting. Report steps read the exact persisted results selected by their
assignments, without depending on calculation objects retained in memory.
Critical-value reports follow saved references to immutable library calculations,
including the actual accepted source. Power reports read
experiment-owned frozen calibrations and rejection counts; timing reports read
saved measurements. See [architecture](docs/architecture.md#durable-results-between-steps).
