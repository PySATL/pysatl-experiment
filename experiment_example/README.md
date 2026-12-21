# Experiment examples

`configs/` contains examples for the current CLI. Paths in a configuration are
resolved from that file's directory. Keep the directory structure when copying
the examples to preserve their shared database and report paths.

| Kind | Configuration | Purpose |
| --- | --- | --- |
| Critical value | `configs/critical_values/normal_critical_value.yaml` or `.json` | Prepare critical bounds under the normal null hypothesis |
| Power | `configs/power/normal_power.yaml` or `.json` | Compare rejection rates under the configured alternatives |
| Efficiency | `configs/efficiency/normal_control_efficiency.yaml` | Analyze results from the power example |
| Time complexity | `configs/time_complexity/normal_time_complexity.yaml` or `.json` | Measure criterion execution time |
| Generation only | `configs/generation_only/normal_generation_only.yaml` or `.json` | Store labelled samples with randomly drawn normal distribution parameters |

The JSON and YAML versions of an example represent the same configuration.
Run the examples by passing their file paths:

```bash
poetry run experiment validate experiment_example/configs/power/normal_power.yaml
poetry run experiment plan experiment_example/configs/power/normal_power.yaml
poetry run experiment run experiment_example/configs/power/normal_power.yaml
```

Run critical value, power and then efficiency to exercise the shared calibration
and power-analysis workflow. Time complexity and generation only run independently. Example runs
write under `experiment_example/data/` and `experiment_example/reports/`.
For starter configurations and commands, see [Quick start](Quick-Start_Template.md).
For an extension with its own provider, see [the custom experiment guide](../docs/custom_experiment.md).
