# Quick start: calibration, power, and performance

This study has three stages: establish decision thresholds under H₀, measure
rejection rates under alternatives, and compare the cost of calculating the
criteria. Each stage is a separate named experiment. Calibration and power share
a database so they can use the same null-distribution catalog. Timing can run
independently.

The example compares Shapiro–Wilk (`SW`) and Anderson–Darling (`AD`) normality
criteria using normal control samples and a uniform alternative. The control
checks empirical rejection rates when H₀ holds; the alternative measures the
ability to detect a different distribution family.

Only current configurations are supported. See the [example index](README.md) for
ready-to-run JSON/YAML files. Files in [legacy/](legacy/README.md) are historical
references and cannot be run with the current CLI.

## Prepare three configuration files

From the repository root, install project dependencies and create starter files:

```bash
poetry install
poetry run experiment init user_data/critical.yaml --type critical_value
poetry run experiment init user_data/power.yaml --type power
poetry run experiment init user_data/timing.yaml --type time_complexity
```

`init` writes configurations without running experiments. It refuses to replace
an existing file. The generated experiment names are `critical`, `power` and
`timing`, taken from the filenames. Names must be unique in your registry; choose
another name with `--name NAME` when starting an independent study.

Edit the generated files in the following sections. YAML blocks below replace
the corresponding sections; they are not complete configuration files.

Keep this storage setting in all three files:

```yaml
storage_connection: sqlite:///data/experiments.sqlite
run_mode: reuse
```

Because the files are all under `user_data/`, they select the same database at
`user_data/data/experiments.sqlite`. Relative paths inside a configuration are
resolved from its directory, even when you run the CLI from elsewhere.

## 1. Calibrate under H₀

This stage estimates the decision thresholds for each criterion, sample size and
significance level. Samples must come from the null family, not the alternative.

In `critical.yaml`, replace `generate`, `scenarios` and `execute` with:

```yaml
generate:
  seed: 42
  samples_count: 200
  sample_sizes: [32, 128, 512]
  write_batch_size: 100
  parallel_workers: 1
scenarios:
  - name: normal_null
    hypothesis: normal
    distribution:
      distribution_type: normal
      distribution_params: {mean: 0, var: 1}
    criteria:
      - criterion_code: SW
        parameters: {}
      - criterion_code: AD
        parameters: {}
execute:
  significance_levels: [0.05]
  read_batch_size: 100
  write_batch_size: 100
  parallel_workers: 1
  catalog_max_statistics: 100000
```

Here `samples_count` is the number of independent simulated samples **at each
sample size**. It is not the number of observations in a sample. The example
generates 600 samples in total. Two hundred simulations make a small workflow
demonstration; choose a larger count for more precise empirical tail bounds.

The library may reuse an equal-count or larger existing null source. The report
shows the source and simulation count actually used. The accepted source must
fit within `catalog_max_statistics`, because the library processes its statistic
population as one bounded array.

## 2. Measure power against an alternative

Power is the probability of rejecting H₀ for samples from a specified
alternative. A higher rejection rate under the alternative means better
detection for that particular scenario. Under the null control, the rejection
rate should instead be assessed against the chosen significance level, allowing
for Monte Carlo uncertainty.

In `power.yaml`, use the same generation settings as calibration, but change
`generate.seed` to `73`. Replace `scenarios` and `execute` with:

```yaml
scenarios:
  - name: normal_control
    hypothesis:
      distribution_type: normal
      distribution_params: {mean: 0, var: 1}
    distribution:
      distribution_type: normal
      distribution_params: {mean: 0, var: 1}
    criteria:
      - criterion_code: SW
        parameters: {}
      - criterion_code: AD
        parameters: {}
  - name: uniform_alternative
    hypothesis:
      distribution_type: normal
      distribution_params: {mean: 0, var: 1}
    distribution:
      distribution_type: uniform
    criteria:
      - criterion_code: SW
        parameters: {}
      - criterion_code: AD
        parameters: {}
execute:
  significance_levels: [0.05]
  read_batch_size: 100
  write_batch_size: 100
  parallel_workers: 1
  calibration_min_samples: 200
  catalog_max_statistics: 100000
```

`hypothesis` describes the null generator used for calibration. `distribution`
describes the observations being tested. In the second scenario, H₀ stays normal
while observations come from a uniform generator using its library defaults.
Each scenario runs only its own criteria. With two scenarios, three sizes and
200 simulations, the configuration requests 1200 samples.

To study another alternative, edit or add a scenario's `distribution`, give the
scenario a descriptive name, and keep its null `hypothesis` consistent with the
calibration. Inspect installed families and their parameters before choosing one:

```bash
poetry run experiment catalog generators
poetry run experiment catalog criteria --hypothesis normal
```

### Changing H₀ and criterion parameters

To generate null samples with mean 2 and variance 4, change the calibration
scenario's `distribution_params` to `{mean: 2, var: 4}`. Make the same change in
each power scenario's `hypothesis.distribution_params` and in the normal
control's `distribution.distribution_params`. Here `var` means variance, not
standard deviation. Leave the alternative generator unchanged if the research
question still concerns uniform observations.

For `SW` and `AD` with empty criterion parameters, this changes the null
generator; it does not turn a normality test into a test of a particular mean
and variance. Fixed null coordinates are supplied to criteria separately. For
example, to test the fully specified normal H₀ with mean 2 and variance 4,
replace the criterion lists in calibration and power with:

```yaml
criteria:
  - criterion_code: KS
    parameters:
      parameters: {mean: 2, var: 4}
```

The nested `parameters` is intentional: the outer mapping holds criterion
constructor options; the inner mapping fixes null-distribution coordinates.
These coordinates must match the null generator. Changing to another null
family also requires selecting criteria available for that family, updating
calibration and power together, and inspecting the new plan.
Update the timing scenario's distribution and criteria as well if it should
compare the revised study's algorithms and input samples.

### Keep calibration and power aligned

| Setting | What to check |
| --- | --- |
| Database | Both configurations must point to the same resolved database to share its catalog. |
| H₀ | Match family, generator parameters and fixed criterion coordinates. |
| Criteria | Match codes and constructor options, not just display names. |
| Sample sizes | Calibrate every size used in power when you want to prepare all sources beforehand. |
| Significance levels | Use the same levels for directly comparable bounds and power reports. |
| Calibration count | Set calibration `generate.samples_count` at least as high as power `execute.calibration_min_samples`. The accepted library source must also fit `catalog_max_statistics`. |
| Power count | Choose power `generate.samples_count` for the precision of rejection-rate estimates; it need not equal the calibration count. |

Power can create a missing null source automatically. An existing undersized
source is an error, rather than a trigger to top it up silently. Running critical
value first gives you control over null generation and its seed. A prepared
source can support additional significance levels, but those levels need their
own bounds. Power intervals describe sampling uncertainty conditional on the
frozen calibration; they do not include calibration uncertainty.

## 3. Measure computational cost

Timing asks how expensive it is to compute a statistic. It does not estimate
power and does not require calibration to finish first.

In `timing.yaml`, use the calibration's `generate` and `scenarios` sections to
compare the same criteria on normal samples. You can reduce `samples_count` for
a trial run or add separate scenarios for other input distributions. Replace
`execute` with:

```yaml
execute:
  measurement:
    mode: calibrated_loop
    warmup_calls: 5
    repeats_per_sample: 1
    target_block_duration_ms: 10
    process_runs: 1
    concurrent_measurements: 1
    library_threads: 1
  read_batch_size: 10
  write_batch_size: 100
```

The calibrated loop times a block of statistic calls and divides by its call
count. This measures average call cost within a block; it does not measure an
individual call's latency. Generation, database operations and criterion
construction are outside the timed statistic call. Measurements use isolated
process sessions, with one measurement active at a time.

Keep hardware, Python/library versions, thread settings and background load
stable when comparing timings. A sample-generation seed makes inputs
reproducible; it does not make elapsed times deterministic. The larger
[timing example](configs/time_complexity/normal_time_complexity.yaml) documents
the full measurement protocol.

## Configure reports and run the study

Each configuration contains a `reports` list. Keep its stage-specific template
and set the output directory as follows:

| File | Built-in template | `results_path` | Host output directory |
| --- | --- | --- | --- |
| `user_data/critical.yaml` | `critical_value_template` | `reports/critical` | `user_data/reports/critical/` |
| `user_data/power.yaml` | `power_template` | `reports/power` | `user_data/reports/power/` |
| `user_data/timing.yaml` | `tc_template` | `reports/timing` | `user_data/reports/timing/` |

For example, the power report can be configured as:

```yaml
reports:
  - template: power_template
    results_path: reports/power
    report_mode: with-chart
    output_format: html
```

Set `output_format: pdf` to save PDF instead of HTML. With PDF output, the
temporary rendered HTML is not retained. Multiple report entries can use
different templates or formats. A custom template uses `template_path` instead
of `template`; choose exactly one per entry.

Validate all three edited files and inspect their plans before running:

```bash
poetry run experiment validate user_data/critical.yaml
poetry run experiment validate user_data/power.yaml
poetry run experiment validate user_data/timing.yaml
poetry run experiment plan user_data/critical.yaml
poetry run experiment plan user_data/power.yaml
poetry run experiment plan user_data/timing.yaml
poetry run experiment run user_data/critical.yaml
poetry run experiment run user_data/power.yaml
poetry run experiment run user_data/timing.yaml
```

`validate` checks configuration structure, values and paths. `plan` also resolves
generator and criterion compatibility and reads existing checkpoints. Neither
command executes the planned generation, calculations or reports. A missing
calibration source may be created later by the power execution step.

Run output includes the execution ID and actual report paths. Inspect
registrations and attempt history with:

```bash
poetry run experiment list
poetry run experiment runs list critical
poetry run experiment runs list power
poetry run experiment runs list timing
```

The default registry is `~/.pysatl-experiment/registry.sqlite`, separate from the
experiment database. To isolate a study, pass `--registry PATH` before **every**
command or set `PYSATL_EXPERIMENT_REGISTRY` for that shell session. The data and
reports for this walkthrough stay under `user_data/`. Docker uses mounted paths;
see [Docker](../docs/docker.md) for commands and persistent volumes.

## Repeat, extend or restart

Set `run_mode` in the configuration, then repeat the same `run CONFIG` command:

| Mode | Behavior |
| --- | --- |
| `reuse` | Reuse compatible saved samples and completed results; perform missing work. Power retains its experiment-owned frozen bounds. |
| `overwrite` | Plan deletion of the experiment's owned working data before recomputation. Keep its registration, name/type identity, execution history and the shared library catalog. |

Each accepted run records a new execution attempt. Successful runs produce
separate report artifacts, including when calculations are reused. A failed run
can be retried with `reuse` to retain completed work. Increasing the requested sample count
can extend a study; an incomplete power aggregate is recalculated from retained
samples rather than treated as a finished result.

Updating the shared catalog does not replace a power experiment's frozen bounds
in `reuse`. `overwrite` allows new bounds to be resolved, but does not empty the
library catalog or guarantee a new random calibration source. Use a separate
database if you need an independent calibration catalog.

For a different research question, use a new experiment name and review the plan
rather than assuming all old results remain applicable. A registered name cannot
change experiment kind, even with `overwrite`. Reports from earlier runs remain
on disk. `experiment delete NAME` is a separate operation requiring confirmation;
it also removes the configuration and registration, so it is not a routine
restart command.

## Optional: analyze efficiency from saved power

Efficiency is a separate secondary analysis, not a prerequisite for timing.
After a successful power run, create a starter with:

```bash
poetry run experiment init user_data/efficiency.yaml --type efficiency
```

Set `power_experiment: power`, select `scenario: uniform_alternative`, and use
significance levels present in the source power results. Keep the same resolved
database. Inspect `plan` before `run`. The numerical fit needs at least three
distinct sample sizes with non-saturated empirical power in the required range;
the default `min_power` is 0.4. The walkthrough's sizes do not guarantee that
condition. Adjust the source power study based on its results. The repository's
[control example](configs/efficiency/normal_control_efficiency.yaml) demonstrates
the workflow, not efficiency against a distinct alternative.

See the [CLI guide](../docs/cli.md),
[configuration reference](../docs/configuration.md) and
[experiment workflow](../docs/experiments.md) for the full contracts and settings.
