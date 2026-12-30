# Configuration

For configuration creation, validation, plan inspection, and historical snapshot
export, see the [CLI guide](cli.md).

## Criterion variants within a scenario

Each criterion in a scenario must have a distinct resolved identity. During
planning, the framework applies the installed criterion defaults before
checking for duplicates. For example, RJ with no options and RJ with
`weighted: false` resolve to the same criterion. Keep one entry or select a distinct
variant supported by the experiment and its calibration backend. The same criterion may appear in
different scenarios.

This check runs in `plan` and `run` before any overwrite step. The error
identifies the scenario and both zero-based positions in `criteria`.
It applies to critical values, power, timing and Bahadur efficiency.
Hodges–Lehmann also checks the selected scenario of its source power run.

## Processor failures

Generation and the power and critical-value calculation settings accept
`failure_policy` (default `fail_fast`) and `failure_threshold` (default `0.01`).
See [Logging and task failures](logging.md) for an example of `isolate`,
threshold semantics and the effects on reuse.

## Time complexity

```bash
poetry install
poetry run experiment run experiment_example/configs/time_complexity/normal_time_complexity.yaml
# Equivalent entry point:
poetry run python -m pysatl_experiment run path/to/config.yaml
```

Each configured report fills an HTML template, optionally with an embedded chart.
Set `output_format: pdf` to convert temporary rendered HTML into PDF; only the
PDF is saved. The supplied example generates PDF. Reuse
mode preserves completed samples and measurements; overwrite explicitly deletes
the selected experiment's stored data before recomputation. Relative storage,
template, and output paths are based on the configuration directory.

`--environment-id ID` supplies an explicit timing environment identity; without
it, the runtime records a stable description of host, OS, processor, and Python.
Use a new identity when relevant execution conditions change.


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


## Hodges–Lehmann efficiency

Generate a starter with `experiment init efficiency.yaml --type efficiency`.
Set `storage_connection` to the same database as the source power experiment.
Select its name with `power_experiment`, one configured `scenario`, and the
`significance_levels` to fit. The planner selects the most recently started
successful power execution. Later failed or running attempts do not change
the selection. Each point comes from the exact aggregate linked to that run,
even when the installed generator or criterion version has changed.

The selected execution must cover the requested scenario and levels. Missing
links or checkpoints cause an error. The planner never combines runs or
falls back to an older successful execution. Run power again with `reuse` to
link compatible checkpoints in a supported database. An overwrite removes
previous bindings and checkpoints even if a later step fails. In that
case complete a new power run before estimating efficiency.

The `hl` measure with the `numeric` method fits the decay of
`log(1 - power)` against sample size. It requires at least three distinct
sizes with empirical power strictly between zero and one and at least
`min_power` (default 0.4). Choose the power experiment's sample sizes and
Monte Carlo counts to cover that range. The fitted exponent is the
negative slope of the weighted regression with an intercept.

The approximate 95% interval measures Monte Carlo uncertainty with the
calibration held fixed. For empirical power p from M independent trials,
the delta method approximates the variance of `ln(1 − p)` by `p / (M(1 − p))`.
The regression uses inverse variance weights `w = M(1 − p)/p`. With weighted
mean sample size n̄, the slope standard error is `1 / sqrt(Σ w(n − n̄)²)`.
The interval is the fitted exponent ± 1.96 standard errors.

This approximation assumes independent counts across sizes and a linear
log-error curve. It treats the selected sizes as fixed and excludes uncertainty
in the critical values and bias from fitting a finite range. Coverage can
deteriorate near the selection threshold or with few rejections or non-rejections.

When both distributions are normal with named `mean` and positive `var`,
the report also shows `KL(hypothesis || alternative)`. For simple hypotheses
at fixed significance, this is the optimal asymptotic rate of decay of the
type-II error probability. A particular test can have a lower rate, and
finite-sample estimates can fall on either side of this reference.

For null and alternative means m₀, m₁ and variances v₀, v₁, the reference is
`0.5 × (ln(v₁/v₀) + v₀/v₁ − 1 + (m₀ − m₁)²/v₁)`.
For nearly equal variances the calculation uses a Taylor expansion of
`x − ln(1 + x)`, where `x = (v₀ − v₁)/v₁`. For extreme inputs it rescales
the variance ratio and mean difference to avoid intermediate overflow.
Near the upper float64 limit it checks the dominant terms with exact
rational arithmetic before converting the result to a float.
If the reference exceeds the finite float64 range, the calculation logs
a warning and stores the numeric fit and its interval with `analytic: null`.
The report then omits the reference. Other families retain the numeric fit
alone. Positive values below the float64 resolution can round to zero.

The `efficiency-v4` cache key recomputes Hodges–Lehmann estimates with the
updated KL calculation on the next run, including in `reuse` mode. Existing
power results can be reused.

Each estimate records its source execution and the counts used in the fit.
Reuse retains exact estimates for the selected source and settings. Overwrite
clears estimates owned by the efficiency experiment before recalculating.
Use `efficiency_template` or custom templates for HTML or PDF reports.

## Numerical Bahadur efficiency

Run the [KS and CvM example](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/efficiency/bahadur_demo.json)
with `poetry run experiment run experiment_example/configs/efficiency/bahadur_demo.json`.
The first full run uses 30,000 null trials at each of eight sample sizes
for each of two criteria (480,000 null statistic evaluations). The PDF and database are
written under `user_data/`. Use the printed report path. Running the same
configuration again reuses completed points, including zero counts.
The interactive efficiency wizard also offers Bahadur in the source section.

Set `experiment_type` to `efficiency`, `measure` to `bahadur` and `method`
to `numeric`. Supply a single `scenario` object with a name, a null
`hypothesis`, an alternative `distribution` and a list of `criteria`.
No power experiment or significance level is required. The criterion's
`parameters.parameters` specifies **fixed** null coordinates. These must
agree with the null generator. Omit coordinates that the selected criterion
estimates from the sample. Choose a compatible criterion, parameterization
and alternative. For example, a test of normality that estimates the mean
cannot detect a pure shift within the normal family.

For each size n the statistic evaluated at the alternative's midpoint
quantiles (i − 0.5)/n defines a deterministic threshold. This approximates
a typical alternative sample for distribution-based statistics. Verify
that this approximation is appropriate for the chosen statistic. The
backend selects the rejection tail. Right and left tails include ties.
Two-sided tests use the library's doubled smaller empirical tail. The
experiment preserves the undoubled count k and the null trial count M.
Null statistics are counted in bounded batches. For two-sided tests the
smaller tail is selected after all batches have been counted.
Default sizes are 1,000 through 10,000 in steps of 1,000. The default
`samples_count` is 10,000 per size and the default `seed` is 42.
Adjust these values to the effect size and runtime budget.

The fit retains empirical p-values at most 0.5. At least five eligible
sizes and three nonzero counts are required. If too many counts vanish,
increase the number of trials or use smaller sizes. For probabilities
above 0.5 try larger sizes. Zero counts enter the binomial likelihood
directly and appear as gaps on the plot of −2 ln(p) / n. BIC selects
between a linear negative log tail and one with an additional logarithmic
term. The reported coefficient is twice the coefficient of n. For a
two-sided test the smaller tail is modeled, since doubling the probability
only changes the intercept. The standard error and 95% Wald interval
condition on the chosen model and retained grid. They do not account for
model selection or finite-size bias. Unavailable uncertainty is shown as N/A.

A zero fitted exponential rate is a valid boundary estimate. After filtering,
the linear model checks the sign of the centered cross-product of sample
sizes and counts using integer arithmetic. A nonnegative sign places the
optimum at zero. For the logarithmic model, the fit first optimizes the
intercept and nonnegative log coefficient at zero exponential rate. The
Karush–Kuhn–Tucker (KKT) condition requires a nonnegative derivative of the
negative log likelihood in the exponential direction, up to numerical
roundoff. Otherwise the full model is fitted. BIC still counts two and
three parameters respectively, including at the boundary.

For a selected zero rate, the report shows 0 for the estimate and N/A for
the standard error and Wald interval. A polynomial decline can produce
this result. The finite grid alone cannot establish a zero asymptotic
rate. All-zero counts still fail the minimum information check.

In `reuse` mode the `bahadur-bic-v2` result key triggers a fresh fit while
preserving compatible `quantile-v3` points. No new simulation is needed
when all those points are present.

The table `efficiency_p_value` stores compact input checkpoints and
`efficiency_result` stores the fit with the observations used for reporting.
Point keys include the resolved distributions, criterion, software revisions,
tail, seed, trial count and size. Changing the grid can reuse overlapping
sizes. Overwrite clears both sets of records for this experiment.

[![Freqtrade CI](https://github.com/PySATL/pysatl-experiment/workflows/PySATL%20CI/badge.svg)](https://github.com/PySATL/pysatl-experiment/actions)
[![Coverage Status](https://coveralls.io/repos/github/PySATL/pysatl-experiment/badge.svg?branch=main)](https://coveralls.io/github/PySATL/pysatl-experiment?branch=main)
[![Documentation](https://readthedocs.org/projects/pysatl-experiment/badge)](https://pysatl-experiment.readthedocs.io)

This is a test framework for goodness-of-fit statistic tests.

## Architecture

The package separates configuration, experiment orchestration, sample processing,
storage contracts, and SQLAlchemy implementations. See [project structure and
module responsibilities](architecture.md).

### Experiment architecture

![Provider registration, configuration and execution components](diagrams/experiment_architecture.svg)

See [the architecture diagrams](architecture.md#experiment-architecture) for
execution scopes, storage and experiment-specific step order, and
[diagram sources](diagrams/README.md) for regeneration instructions.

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

See the [CLI guide](cli.md) for all commands.


## Empirical critical-value experiments

See the critical-value example in
[YAML](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/critical_values/normal_critical_value.yaml) or
[JSON](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/critical_values/normal_critical_value.json).

Configuration contains `generate`, associated `scenarios`, `execute`, and
multiple `reports`. `execute.significance_levels` is a nonempty unique list of
exact decimals in (0, 1), with at most ten fractional decimal places, matching
the library store precision. `generate.samples_count` is the sole simulation
count; no separate monte_carlo_count is configured.

The source distribution must belong to the tested null family, and any fixed
null coordinates must match the resolved generator parameters. Unknown null
coordinates remain unknown. Library calibration guards and declared critical
areas determine whether a criterion can be published and whether lower,
upper, or both bounds are calculated. The parser validates structure without
library discovery; compatibility is checked during planning.

`execute.read_batch_size`, `write_batch_size`, and `parallel_workers` control
statistic processing. Samples are saved in atomic batches; scalar statistics
are transient. Reuse fills missing samples, including when the simulation count
grows. Changing significance levels retains samples and uses native library
calculations for the requested levels.

Generated samples are evaluated through criterion in bounded batches by
`PreparedStatisticDistributionResolver`, which supplies the native `DistributionService`. No additional Monte Carlo
simulation is started. The library owns source persistence, linear empirical
quantiles with repeated-value weights, critical-bound caching, and immutable
result archives. `execute.catalog_max_statistics` bounds both the prepared
population and accepted source; increase it explicitly for larger populations.
The library requires a complete bounded array, so this operation is not streaming.

The catalog retains an equal-count or larger source. The native service rereads
the source actually accepted by storage before calculating bounds. Consequently,
the report may describe a larger or previously accepted source rather than the
newly prepared statistics. It shows the actual count and immutable source ID.

The experiment-owned `critical_value_reference` table contains only the experiment
name, exact work identity, and library calculation ID. Work identity includes the
statistic range, resolved criterion revision, null identity, and significance level.
Reports retrieve archived calculations through `AbstractCriticalValueService`;
they do not use current catalog rows or recalculate bounds. Reuse keeps existing
references. New levels are calculated from the then-current accepted source and
receive new references. A missing referenced archive is an error.

Overwrite deletes experiment-owned references and samples.
Full deletion also removes registration, configuration, and execution history.
Both preserve the shared catalog and library archives. Library persistence and
reference writes use separate transactions: a failure can leave an unreferenced
library archive, and a retry can safely complete the reference write.
The `critical_value_template` generates PDF from temporary HTML, with optional
critical-bound curves. Only the final PDF is retained.


## Power

Power experiments (`experiment_type: power`) use the standard configuration loader
and path resolution rules. See `experiment_example/configs/power/normal_power.yaml`
or `normal_power.json` in the same directory.

Each scenario defines two distributions using `distribution_type` and
`distribution_params`. The `hypothesis` object specifies the null distribution
(H₀) used for calibration. The `distribution` object specifies how to generate
the samples to test. The two distributions can belong to different families.
The framework resolves criteria against the H₀ family and checks that fixed
criterion parameters are compatible with the null distribution generator.

The `execute` section includes `significance_levels`, `read_batch_size`,
`write_batch_size`, `parallel_workers`, `calibration_min_samples` (default 1,000),
and `catalog_max_statistics` (default 100,000). The minimum cannot exceed the maximum.

The calculation step reuses calibration data from the library catalog in the
same database. If no matching entry exists, the step runs `calibration_min_samples`
Monte Carlo simulations using the generator and parameters from `hypothesis`.
It saves the resulting distribution and caches the critical values. If an
existing entry falls outside the configured limits, the step reports an error
and leaves the entry unchanged.

`generate.seed` controls the evaluation samples and, on a catalog miss,
a separate Monte Carlo stream for the null distribution. Running
`critical_value` first lets you choose a separate calibration seed and count.
Changing the power seed leaves existing catalog entries and frozen bounds
intact. In `reuse` mode, a power experiment keeps its saved critical values
even after catalog updates.

Power checkpoints preserve the existing `power_result` and `power_calibration`
keys. Parameter mapping order does not affect identity. Array order matters.
On SQLite and PostgreSQL, concurrent writes of identical counts or frozen
calibrations reuse the stored row. A different value for the same key raises
a conflict and rolls back the entire batch. Previously committed batches remain
available. In a [compatible database](architecture.md#experiment-schema-version),
a power run creates the `power_execution_result` table if absent and records
links for that execution only.

The `power_template` report includes a plot and tables. The example uses
`output_format: pdf`. Wilson intervals quantify only the sampling uncertainty
in the rejection rate for a fixed calibration. To estimate the test's size,
add a control scenario that generates samples under H₀. Calibration and
evaluation use separate streams even with identical seeds and distributions.

## Experiment identity and permanent deletion

The CLI registers a validated configuration before execution. An experiment
name identifies one kind, configuration file, and database in the user registry;
changing its kind, configuration location, or database under the same name is
rejected, including in overwrite mode. Runtime factories also retain the name's
kind in the experiment database. Overwrite preserves both identities.

```bash
poetry run experiment run path/to/config.yaml
poetry run experiment delete experiment-name
# Adopt an existing configuration without executing it:
poetry run experiment register path/to/config.yaml
```

`delete` displays the registered configuration and database and requires an
interactive confirmation, with **No** as the default. Through the deletion facade
it removes all registered experiment-owned database records in one transaction,
then the configuration file, then the registration. Other experiments, shared
library calibrations, generated reports, and the database file are preserved.
The name can be reused for a new experiment after permanent deletion completes.

The default registry is `~/.pysatl-experiment/registry.sqlite`. Select another
registry with `experiment --registry /path/registry.sqlite ...` or the
`PYSATL_EXPERIMENT_REGISTRY` environment variable. Use the same registry for all
commands managing the same experiments. It records absolute configuration paths
and database URLs, so it should stay with the user's execution environment.

An active CLI run reserves its name, preventing concurrent runs and permanent
deletion. Reservations are released on success or failure; a crashed local
process is detected by its PID and creation time. The schema check precedes the deletion reservation. Incompatible storage
leaves the registration unchanged. If cleanup fails after reservation, new
runs are blocked until `delete` is retried.
A missing configuration or SQLite database does not prevent cleanup. Database
and filesystem changes are not one atomic transaction. If the configuration
path now contains another experiment, deletion refuses to remove it.

Overwrite still uses the experiment's scoped deletion step. In particular,
`TimeComplexityDeletionStep` delegates to `TimeComplexityDeletionFacade`; it does
not remove the configuration or registry entry and requires no CLI confirmation.
Extensions register their deletion DAO with `ExperimentDeletionFacade`; the
SQLAlchemy deletion factory accepts additional experiment-owned tables.
Programmatic `ConfiguredExperimentRunner` callers can supply a
`registration_scope` returning the registry's `execution(registration)` context
manager to share the CLI's global name ownership and active-run protection.

In Docker, persist the registry with the configuration and database volume:

```bash
docker run --rm -it \
  -e PYSATL_EXPERIMENT_REGISTRY=/app/user_data/registry.sqlite \
  -v "$PWD/user_data:/app/user_data" IMAGE delete experiment-name
```

Use the same mount location when registering, running, and deleting. `-it` allows
interactive confirmation.


## Interactive creation

Use `experiment init configs/experiment.yaml --interactive` to select the kind
and configure its settings in an arrow-key terminal wizard. Scenarios and reports
can be added, edited, or removed. The final review menu supports preview and
returning to sections; validation runs before saving, with relative paths resolved
against the destination file. See the [CLI guide](cli.md#create-and-edit-configurations)
for controls, parameter input, cancellation, and script usage.

## Labelled sample generation

Use `generation_only` to build a dataset from one distribution without running
criteria or producing reports. The normal distribution example is available in
[YAML](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/generation_only/normal_generation_only.yaml) and
[JSON](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/generation_only/normal_generation_only.json).

```yaml
experiment_type: generation_only
experiment_name: normal_training
storage_connection: sqlite:///training.sqlite
run_mode: reuse
generate:
  seed: 42
  sample_sizes: [50, 100]
  samples_count: 100
  write_batch_size: 25
  parallel_workers: 2
distribution:
  distribution_type: normal
  distribution_params:
    mean: {type: random_uniform, low: -5, high: 5}
    var: 1
```

This creates 100 samples of each size, 200 in total. Numeric arguments are
constant. Each uniform argument is drawn independently for every sample.
Uniform rules use the `labelled-v2` series identifier. Constant-only
configurations use `labelled-v1`. Start with new storage for pre-release data.
Both bounds must satisfy the generator's parameter constraints. Omitted
arguments use generator defaults. Planning checks the installed generator
before any overwrite.

Run and read a configuration directly from Python with the same registry and
storage conventions as the CLI. An explicit `registry_path` takes precedence over
`PYSATL_EXPERIMENT_REGISTRY`, then `~/.pysatl-experiment/registry.sqlite` is the
fallback. Both entry points honor `PYSATL_EXPERIMENT_LOCK_DIRECTORY`.
Reading stored samples does not require a registry.

```python
from pysatl_experiment.generation import iter_labelled_samples, run_generation

path = "training.yaml"
result = run_generation(path, registry_path="registry.sqlite")
if result.status == "succeeded":
    for row in iter_labelled_samples(path, sample_size=50, batch_size=32):
        print(row.key, row.distribution_type, dict(row.parameters), row.sample_seed)
        observations = row.sample.values
```

The reader selects the experiment, distribution, series and index range from
the config. Omitting `sample_size` streams all configured sizes in their listed
order, then by zero-based index. It opens storage for reading only. Finish
generation before reading and keep the config and database unchanged while
iterating. Each size is read in pages using the same bounded query. The DAO
returns a `DataBatch` with an opaque `next_cursor` valid only for that query and
read operation. A missing index raises `ValueError`, even after earlier batches
have been delivered. Each row carries a detached, read-only sample.

With `reuse`, increasing the count fills missing indices. Changing worker or
batch settings preserves the series. Changing the seed, parameter rules or
generator revision creates a new series. Use `overwrite` to replace all
series for this name while retaining execution history.
