# Logging and task failures

Use global options before the command. For example, to capture a run and its
step transitions, run

```bash
experiment --log-level INFO --log-file experiment.jsonl run configs/timing.yaml
```

The default level is WARNING. The CLI writes human-readable logs to stderr.
The optional UTF-8 log file contains one JSON object per line. It rotates at
10 MiB and keeps five backups. Progress output stays separate.

Set `PYSATL_EXPERIMENT_CONSOLE_WIDTH=120` to wrap console logs at 120 columns.
This setting leaves JSON logs and progress output unchanged. An unset, invalid
or nonpositive value keeps automatic terminal sizing, with a 200-column fallback
under pytest, in notebooks or when the terminal size is unavailable.
Python callers can override the setting with `get_rich_console(width=80)`
or request Rich automatic sizing with `width=None`.

Records contain a UTC timestamp, level, logger and message. Run events carry
`experiment_name`, `experiment_type` and `execution_id`. Step transitions
include `step`, zero-based `position`, `status`, `tasks_total` and `tasks_failed`.
Failed runs include `failed_steps` and the traceback. Uncaught exceptions reach
the CLI exception hook at CRITICAL level. Keyboard interrupts keep their usual
handling. Treat logs as sensitive because tracebacks can include input values.

## Worker processes

Process-based batch runners use a queue created with the same spawn context
as the worker pool. A listener in the parent dispatches worker records to its
handlers and drains the queue after the pool closes. Each worker adds its PID
as `worker_id` unless the caller supplied one. Thread workers share the parent
logging configuration.

Python callers can pass a logging dictionary to
`setup_logging({"log_config": config}, level="INFO", filename="experiment.log")`.
The added file handler uses the custom formatter named `json`, then `standard`,
then Python's default formatter. The CLI uses the built-in configuration.

## Task failure policy

Set these fields independently in `generate` and in the `execute` section of
power and critical-value experiments. This example shows generation settings.

```yaml
generate:
  seed: 42
  samples_count: 1000
  sample_sizes: [20]
  parallel_workers: 2
  failure_policy: isolate
  failure_threshold: 0.01
```

| Failure | Behavior |
| --- | --- |
| Configuration validation | Reject the configuration before starting a run. |
| Processor exception with `fail_fast` (default) | Propagate the first observed error. |
| Processor exception with `isolate` | Log the exception, skip the result and continue processing. |
| Failure share above the threshold | Raise `TaskFailuresExceededError` after draining the batch run. |
| Reader, writer, report or other step error | Stop the plan and record the failed step. |

The threshold is a fraction from 0 through 1, defaulting to 0.01. Each
batch runner invocation counts its completed processor calls, including
failures, across all write buffers. With 100 inputs and a threshold of 0.01,
one failure is tolerated and two exceed the threshold. The same rule applies
to sequential processing and worker pools. Already committed writes survive
a failure. An unfinished write buffer is flushed only on normal completion.
During overwrite, generated batches remain provisional until the whole
generation group succeeds. They do not increment the per-batch durable
counter. A failure within the allowed isolation threshold can still commit
a partial set of samples. Use `reuse` to fill the remaining gaps.

Isolation can leave gaps. A downstream step that requires a complete sample
range or a complete power estimate can still fail. Incomplete power aggregates
are left unsaved so that reuse can recompute them. Check failure counts before
interpreting results, especially if failures depend on the sample values.

## Execution history

SQLAlchemy creates `experiment_execution_step` alongside the run history on
the next run, including in existing databases. Earlier runs have no step rows.
Each plan position starts as `pending`, becomes `running` and ends as `done`
or `failed`. Terminal rows store processor counts. Steps without batch
processing have zero counts. An abrupt exit can leave a running step without
final counts. During atomic overwrite, step transitions are deferred until
the transaction ends. An abrupt exit can leave those positions pending.
Inspect an execution with a bound execution ID using

```sql
SELECT position, step_id, status, tasks_total, tasks_failed
FROM experiment_execution_step
WHERE execution_id = :execution_id
ORDER BY position;
```

[Explicit recovery](cli.md) marks verified interrupted attempts and their
`running` steps as `failed` in one transaction. The run error explains the
recovery. The finish timestamp records when recovery was requested, bounded
below by the start time to account for clock skew. The reported duration
can include downtime. The actual crash time is unknown. Pending and terminal
steps, recorded counters, results and reports remain unchanged.

Reuse and overwrite preserve this history. Planners use saved experiment data
to determine the next plan. Confirmed deletion removes the experiment's history.
