# PySATL Experiment v1.0.0

The first stable release of **pysatl-experiment** provides reproducible statistical experiments through JSON or YAML configurations, SQLite or PostgreSQL storage, resumable execution, permanent run history, and HTML or PDF reports.

## Highlights

- Five built-in experiment types: `critical_value`, `power`, `efficiency`, `time_complexity`, and `generation_only`.
- Separate random streams for calibration, power evaluation, timing, and Bahadur simulation.
- Shared critical-value calibrations with exact power-result bindings for every execution.
- Hodges–Lehmann efficiency from the latest successful power run and direct Bahadur efficiency without a prior power run.
- Reuse and overwrite workflows with bounded, checkpoint-based planning.
- Execution history, configuration snapshots and export, interrupted-run recovery, and named experiment registration.
- Extensible provider architecture for custom experiment types, persistence backends, configuration formats, and report templates.
- CLI and Docker workflows backed by the same wheel and bundled resources.

## Experiment types

| Type | Purpose |
| --- | --- |
| `critical_value` | Estimate critical values and publish reusable null calibrations. |
| `power` | Evaluate rejection rates and bind each run to the exact result and calibration IDs it used. |
| `efficiency` | Estimate Hodges–Lehmann efficiency from saved power curves or Bahadur efficiency directly. |
| `time_complexity` | Measure criterion execution time with an explicit environment identity and isolated process sessions. |
| `generation_only` | Generate labelled samples with fixed or per-sample randomized distribution parameters. |

## Reliability and data management

- Every accepted run receives an `execution_id` and stores its validated configuration, status, timestamps, and report paths or traceback.
- Reuse continues missing work; overwrite replaces experiment-owned calculation state while preserving registration and history.
- Power runs retain exact `result_id` and `calibration_id` references across reuse. Efficiency ignores later failed or running power attempts.
- `experiment delete NAME` removes experiment-owned records, its configuration, and registration after confirmation. Shared calibrations, reports, other experiments, and the database file remain.
- Relative storage, template, and output paths resolve from the configuration directory, consistently in local and mounted Docker workspaces.
- Passwords and common credential parameters are redacted from registry entries, execution snapshots, displayed configurations, and exports.

## Requirements

- Python **3.10, 3.11, or 3.12**.
- `pysatl-criterion>=2.0.0,<3.0.0` from PyPI; the lock file pins 2.0.0.
- SQLite by default; install `pysatl-experiment[postgres]` for PostgreSQL.

## Upgrade notes — read before running

1. **Start with a new experiment database or PostgreSQL schema.** Alembic revision `0001_initial` applies to new storage only. Pre-release experiment databases are rejected and are not migrated. Keep them for export with the original build.
2. The legacy package and CLI have been removed. Use `experiment run CONFIG` or `python -m pysatl_experiment run CONFIG`.
3. Legacy configurations are not converted automatically. Create a current template with `experiment init CONFIG --type TYPE` and transfer settings manually.
4. Review relative paths when moving a configuration: they are based on the configuration file's directory.
5. In overwrite mode, a later power failure does not restore previous data. Complete a new power run with reuse before estimating dependent efficiency.

## Install

```bash
python -m pip install pysatl-experiment
experiment --version
```

PostgreSQL:

```bash
python -m pip install "pysatl-experiment[postgres]"
```

## Quick start

```bash
experiment init user_data/critical.yaml --type critical_value
experiment validate user_data/critical.yaml
experiment plan user_data/critical.yaml
experiment run user_data/critical.yaml --json
experiment runs list critical
```

The starter creates 1,000 samples at each of sizes 16, 32, and 64. Review generation and report settings before a large run.

## Docker

Stable releases publish `pysatl/pysatl-experiment:v1.0.0` and update `latest` after the wheel and image checks succeed.

```bash
docker compose pull pysatl-experiment
docker compose run --rm pysatl-experiment --help
```

Persist `user_data/` and keep the shared lock volume for all containers using the same registry.

## Distribution changes

- The bundled license matches the Apache-2.0 package metadata.
- PyPI and Docker use the same verified wheel.
- Release CI checks PostgreSQL integration, clean wheel installation, PDF generation, and Docker smoke workflows before publication.
- The pre-push hook validates the Poetry lock file correctly.

**Full changelog:** `CHANGELOG.md` in the repository.
