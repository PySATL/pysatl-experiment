# Historical configurations — unsupported

These files are retained for reference only. They belong to earlier schemas and
cannot be validated or run with the current `experiment` CLI. Their content,
including old paths and experiment names, is preserved without conversion.

| Historical file | Current example under `../configs/` |
| --- | --- |
| `critical_values/normal_critical_values.json` | `critical_values/normal_critical_value.json` or `.yaml` |
| `power/normal_power.json` | `power/normal_power.json` or `.yaml` |
| `time_complexity/normal_time_complexity_current.json` and `.yaml` | `time_complexity/normal_time_complexity.json` or `.yaml` |
| `generation_only/normal_generation_only.json` | No built-in generation-only command handler is registered |

The plural critical-value filename is a historical schema, not another encoding
of the supported singular example. The `_current` suffix in the historical
time-complexity files was used by an earlier implementation and does not indicate
current compatibility. Directory placement distinguishes the historical power
file from its supported replacement with the same filename.

Use the [current examples](../README.md) or create a fresh configuration with
`experiment init CONFIG --type TYPE`. Historical files are not included in the
supported example workflow or its end-to-end checks.
