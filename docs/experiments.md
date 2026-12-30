# Experiment workflow

A typical study calibrates a criterion under a null hypothesis, evaluates its
power against alternatives, and measures the cost of calculating its statistic.
These are separate named experiments and can share a database.

## 1. Calibrate under the null hypothesis

```bash
poetry run experiment init configs/critical.yaml --type critical_value
poetry run experiment validate configs/critical.yaml
poetry run experiment plan configs/critical.yaml
poetry run experiment run configs/critical.yaml
```

A critical-value experiment evaluates criteria on generated samples, delegates bounds to the library,
and publishes its calibration to the shared catalog. The starter
enables publication. Keep this enabled when the next experiment needs that
calibration.

## 2. Evaluate power

```bash
poetry run experiment init configs/power.yaml --type power
poetry run experiment validate configs/power.yaml
poetry run experiment plan configs/power.yaml
poetry run experiment run configs/power.yaml
```

Because these configurations are in the same directory, their default
`sqlite:///data/experiments.sqlite` paths select the same database. Match null
hypothesis parameters, criterion options, sample sizes, and significance levels
between calibration and power. The calibration's sample count must meet the
power configuration's minimum requirement. If no source exists, power creates
one using the scenario's null generator and
`execute.calibration_min_samples` Monte Carlo simulations, then saves the source and caches
bounds. An existing undersized source is an error. Run critical value first when
you need a separate calibration seed. The same seed is safe for calibration
and evaluation because their random streams are distinct.

The power starter uses uniform alternative observations against a normal null
hypothesis. Edit the scenarios to represent the alternatives relevant to your
research. Changing the shared catalog does not replace a power experiment's
already frozen calibration in reuse mode.

## 3. Estimate efficiency from saved power

```bash
poetry run experiment init configs/efficiency.yaml --type efficiency
```

Before planning, edit these two fields in `configs/efficiency.yaml` for the
starter experiment from step 2.

```yaml
power_experiment: power
min_power: 0
```

The source name comes from `power.yaml`. The starter has only three sample
sizes, and the smallest can have power below the default cutoff of 0.4.
Setting the cutoff to zero lets this demonstration use all three points
with power strictly between zero and one. For a research study, choose a
range of sizes that meets your intended cutoff.

```bash
poetry run experiment plan configs/efficiency.yaml
poetry run experiment run configs/efficiency.yaml
```

Verify the scenario name and significance levels match the latest successful power run. The plan
uses the power result counts, and the report shows the estimated exponent,
its approximate interval, and the points used. See the
[efficiency settings](configuration.md#hodgeslehmann-efficiency) for the
required range of power values. The repository also contains a runnable
[efficiency example](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/efficiency/normal_control_efficiency.yaml)
for the YAML [critical values](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/critical_values/normal_critical_value.yaml)
and [power](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/configs/power/normal_power.yaml) examples.
It uses the null-control scenario to demonstrate the workflow without interpreting
the fitted slope as efficiency against a distinct alternative.

### Estimate Bahadur efficiency directly

Choose the [Bahadur settings](configuration.md#numerical-bahadur-efficiency)
for a standalone fit. The demo supplies both distributions and fixed null
parameters for KS and CvM. It runs without a previous power calculation.

```bash
poetry run experiment plan experiment_example/configs/efficiency/bahadur_demo.json
poetry run experiment run experiment_example/configs/efficiency/bahadur_demo.json
```

## 4. Measure statistic performance

```bash
poetry run experiment init configs/timing.yaml --type time_complexity
poetry run experiment plan configs/timing.yaml
poetry run experiment run configs/timing.yaml
```

Configure the same criteria and relevant distributions to study calculation
cost. Timing execution uses independent process sessions. Keep the measurement
environment stable when comparing results.

## Generate a standalone dataset

For [labelled samples](configuration.md#labelled-sample-generation), run a separate experiment.

```bash
poetry run experiment init configs/training.yaml --type generation_only
poetry run experiment plan configs/training.yaml
poetry run experiment run configs/training.yaml
```

## Inspect and repeat

```bash
poetry run experiment list
poetry run experiment runs list critical
poetry run experiment runs list power
poetry run experiment runs list timing
```

Each configuration uses its filename stem as the default experiment name.
Repeat `run CONFIG` in reuse mode to fill missing checkpoints; each invocation
records a new execution attempt. Reports are separate artifacts for each run.

See the [CLI guide](cli.md) for history inspection and configuration recovery,
and [Configuration](configuration.md) for detailed settings and the repository's
larger examples.

## Numeric batch optimization

Power rejection counting and timing-report running means use private static
Numba kernels with `@jit(nopython=True, cache=True)`. Kernels receive only the
current batch and scalar state. Rejection boundaries remain strict, and the
running mean preserves the original operation order without `fastmath`.
Power batches of at most 8 values and report windows of at most 16 values use
Python loops to avoid NumPy conversion and JIT dispatch overhead.

The benchmark compares the original loops with the production dispatch paths,
including conversion of Python lists into float64 arrays. Each steady timing is
the median of seven repeats after warmup. Inputs are deterministic. It excludes
database access, criterion evaluation, rendering, and compilation, so these
ratios describe numeric aggregation, not complete experiments.

An example run on macOS ARM64 with Python 3.11.11, NumPy 2.4.6, and Numba 0.68.1:

| Operation | Batch size | Before, µs | After, µs | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Power rejection count | 100 | 8.04 | 2.18 | 3.69× |
| Power rejection count | 1024 | 81.65 | 18.05 | 4.52× |
| Power rejection count | 100000 | 8009.30 | 1746.04 | 4.59× |
| Timing running mean | 100 | 3.66 | 2.58 | 1.42× |
| Timing running mean | 1024 | 40.20 | 22.53 | 1.78× |
| Timing running mean | 100000 | 4050.44 | 2213.87 | 1.83× |

The default power write batch is 100. The default timing-report read window is
10, where Python remains preferable; this run measured 0.49 µs before and
0.54 µs after dispatch. Large-window speedups require configuring larger read
batches and do not imply faster reports with the default window size.

With an initially empty `NUMBA_CACHE_DIR`, first calls took 0.31 seconds for
power counting (including Numba initialization) and 0.039 seconds for the
running mean. Subsequent processes can reuse the disk cache; first-call
latencies depend on environment, input types, and cache state. Short runs can
therefore be slower despite faster steady numeric loops.

The benchmark also evaluated an experimental finite-value scan without enabling
it in `Sample`. At 100000 observations, including the existing immutable-buffer
copy, it took 50.63 µs versus NumPy's 30.13 µs. Sample validation continues to
use NumPy.
