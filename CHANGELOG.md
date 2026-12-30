# Changelog

## v1.0.0 — 2026-12-30

The first stable release supports reproducible statistical experiments
with JSON or YAML configurations, SQLite or PostgreSQL storage, and
HTML or PDF reports.

### Requirements and upgrading from pre-release builds

- Start with a new experiment database or PostgreSQL schema. Alembic revision
  `0001_initial` applies to new storage only. Pre-release experiment databases
  are rejected without migration. Keep them for export with the original build.
- Use Python 3.10, 3.11, or 3.12. The package requires
  `pysatl-criterion>=2.0.0,<3.0.0` from PyPI. The lock file pins version
  2.0.0. PostgreSQL users can install `pysatl-experiment[postgres]`.
- The legacy package and CLI have been removed. Use `experiment run CONFIG`
  or `python -m pysatl_experiment run CONFIG`. Legacy configurations are
  not converted automatically. Generate a current template with
  `experiment init CONFIG --type TYPE` and transfer your settings.
- Relative database, template, and output paths resolve from the configuration
  directory. Check these paths when moving an existing configuration.

### Experiments and results

- Calibration, power evaluation, timing and Bahadur simulation use separate
  random streams. Calibration and evaluation samples remain distinct even
  when both configurations specify the same seed and distribution.
  When the catalog lacks a calibration, power uses a separate Monte Carlo
  stream derived from `generate.seed`.
- Generate labelled samples with `generation_only` using fixed parameters
  or parameters drawn for each sample.
- Share critical-value calibrations across experiments. Power calculations
  retain the selected bounds when a run resumes.
- Measure criterion execution time with `time_complexity`. Each scenario
  pairs a distribution with the criteria to benchmark.
- Estimate Bahadur efficiency from simulated null tail probabilities
  without a prior power run.
- Each power run links its `execution_id` to the exact results it used,
  including reused counts. Hodges–Lehmann efficiency reads the latest
  successful power run and ignores later failed or running attempts.
  Estimates include the analytic Kullback–Leibler exponent when available.
- In `overwrite` mode, power removes previous results and links when
  generation commits. If a later step fails, complete a new power run
  with `reuse` before estimating efficiency.
- Inspect execution history with `experiment runs list NAME`. Each execution
  records its validated configuration and status, plus report paths on
  success or a traceback on failure.
- Register an existing configuration with `experiment register CONFIG`.
  A name identifies one experiment type across runs. Confirming
  `experiment delete NAME` removes the experiment's records, configuration
  file, and registration. Shared calibrations and report files remain.

### Distribution

- The bundled license now matches the Apache-2.0 package metadata.
- Stable releases use the same wheel for PyPI and Docker. CI checks PostgreSQL
  integration, installs the wheel in a clean environment, and generates a PDF
  before publishing.
- The pre-push hook now runs `poetry check --lock` once without passing
  filenames, so Poetry can validate the lock file on pushes that change files.
