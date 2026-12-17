# Quick start: calibration, power, and performance

Only configurations for the current architecture are supported. Runnable examples
are listed in the [example index](README.md). Historical configurations are kept
separately in [legacy/](legacy/README.md) and cannot be run with the current CLI.

Create current configurations from bundled templates:

```bash
poetry run experiment init user_data/critical.yaml --type critical_value
poetry run experiment init user_data/power.yaml --type power
poetry run experiment init user_data/timing.yaml --type time_complexity
```

Review each file before running it. Configure the tested hypothesis, generators,
criteria, sample sizes, simulation counts, significance levels, and reports.
The starter files share a database at `user_data/data/experiments.sqlite`.
Paths inside each configuration resolve relative to its directory.

Validate and inspect the work, then run the experiments:

```bash
poetry run experiment validate user_data/critical.yaml
poetry run experiment plan user_data/critical.yaml
poetry run experiment run user_data/critical.yaml
poetry run experiment run user_data/power.yaml
poetry run experiment run user_data/timing.yaml
```

The critical-value experiment prepares the shared calibration catalog. Power
experiments can reuse that catalog; if a required source is absent, they can
simulate it automatically. Time complexity measures criterion execution time
in isolated processes. Set `output_format: pdf` for PDF reports.

Inspect registration and execution history:

```bash
poetry run experiment list
poetry run experiment runs list critical
```

For container commands and persistent mounts, see [Docker](../docs/docker.md).
For configuration details, see the [CLI guide](../docs/cli.md) and
[experiment workflow](../docs/experiments.md).
