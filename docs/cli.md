# Command-line interface

The `experiment` command manages configuration files, named experiments, and
individual execution attempts. It supports time complexity, critical-value,
and power experiments through the same interface.

Run commands with `poetry run experiment` after installing the project. The
module entry point is equivalent:

```bash
poetry run experiment --help
poetry run python -m pysatl_experiment --help
```

## Quick start

Create and review a configuration, inspect the plan, then execute it:

```bash
poetry run experiment init configs/timing.yaml --type time_complexity
poetry run experiment config show configs/timing.yaml
poetry run experiment validate configs/timing.yaml
poetry run experiment plan configs/timing.yaml
poetry run experiment run configs/timing.yaml
```

`init` creates a configuration only. `run` registers its name automatically.
The default experiment name is the destination filename without its extension;
use `--name NAME` to choose another name. Starter configurations use seed 42,
1000 samples at each of sizes 16, 32, and 64, and an HTML report. Review those
settings before running a large experiment.

Relative paths inside a configuration are based on that configuration's
folder. For example, a generated configuration at `configs/timing.yaml` uses
`configs/data/experiments.sqlite` and `configs/reports/`. JSON and YAML output
are selected by the filename extension.

## Execution progress

`run` displays a progress bar on stderr, including with `--json`; stdout retains
its normal text or JSON result. The overall bar counts completed plan assignments
and names the current step. Empty plans show `No work`, and failed execution shows
`Failed` without counting the unsuccessful assignment as complete.

All three built-in kinds display internal work through a shared observer:

| Operation | Completed work | Confirmed saved work |
| --- | --- | --- |
| Generation | Generated samples | Samples committed by the DAO |
| Time complexity | Measurement blocks received in the parent process | Blocks committed in output batches |
| Power | Checked samples, separately from calibration | Samples represented by a committed aggregate; calibration snapshots separately |
| Critical value | Null-sample statistics when calculated | Series with committed library results and experiment references |

A counter such as `1240/2100 blocks · saved 1200` means that 40 accepted results
are still buffered. Successful writer callbacks are not automatically considered
commits: power accumulators and prepared-statistic lists are held in memory.
Reuse totals describe the assigned work, rather than recounting the whole dataset.
Opaque calibration and native operations show their phase without an invented
percentage. Reports show result reading, chart preparation, HTML rendering, and
PDF conversion.

Notifications remain in the parent process, including for threaded or process
workers. Display updates are throttled and synchronous, outside timed statistic
calls; no background display thread runs during measurements. Parent-side
rendering can still affect overall throughput, so benchmark comparisons should
use the same presentation settings.

## Commands

| Command | Purpose |
| --- | --- |
| `init CONFIG [--type TYPE] [--interactive]` | Create a validated starter file or open the configuration wizard |
| `validate CONFIG` | Check configuration structure, values, and file paths |
| `plan CONFIG` | Read checkpoints and show planned step assignments |
| `run CONFIG` | Execute an up-to-date plan and save the attempt's history |
| `register CONFIG` | Register a configuration without running it |
| `list` | List registered experiments |
| `show NAME` | Show registration details and the most recently started attempt |
| `delete NAME` | Delete owned database records, configuration, and registration after confirmation |
| `config show CONFIG` | Show validated settings, defaults, and resolved paths |
| `config export NAME --execution ID --output CONFIG` | Recover a configuration snapshot from history |
| `runs list NAME` | List execution attempts for an experiment |
| `runs show NAME ID` | Show an attempt's snapshot, outcome, reports, and error |
| `catalog types` | List registered experiment kinds |
| `catalog criteria [--hypothesis FAMILY]` | List criterion codes, parameters, and descriptions |
| `catalog generators` | List installed generator families and constructor parameters |
| `catalog templates` | List bundled report template names |

Every command has its own `--help` screen.

## Create and edit configurations

```bash
poetry run experiment init configs/critical.yaml --type critical_value --name null_calibration
poetry run experiment init configs/power.json --type power
```

`init` refuses to replace an existing file. It validates the generated document
before writing, and does not register the experiment, create a database, generate
samples, or build reports.

To create a configuration through the terminal wizard:

```bash
poetry run experiment init configs/experiment.yaml --interactive
# Skip the experiment-type menu when you already know the kind:
poetry run experiment init configs/timing.yaml --type time_complexity --interactive
```

Choose an experiment with **Up/Down** and **Enter**. Use **Space** to toggle
criteria in a multiple-selection list, then **Enter** to continue. The wizard
visits identity/storage, generation, scenarios, calculation settings, and reports.
It uses the registered starter as editable defaults; `--name` supplies the initial
name. Enter accepts the displayed default in a text field.

Each scenario associates its own source distribution with its own criteria.
For power experiments, the source distribution is the alternative; the wizard
asks separately for the null distribution and its parameters. For timing,
choose individual calls or calibrated blocks, including the target duration.
Advanced menus expose batch sizes, generation workers, calculation workers where
supported, and measurement settings. Timing measurements remain sequential.

The scenarios and reports menus support adding, editing, and removing entries.
Constructor signatures are displayed as parameter hints; add named parameters
one at a time and enter each value as JSON (`1`, `true`, `"text"`, `[1, 2]`).
Unspecified parameters retain library defaults. The catalog offers installed
components; a manual identifier option also supports components absent from the
catalog. Catalog suggestions do not establish runtime compatibility.

After the initial pass, the review menu lets you revisit any section, preview
the YAML/JSON, or choose **Validate and save**. Answers persist when revisiting
sections. Validation errors return to this menu with the draft intact, allowing
you to correct the indicated fields and retry. The wizard saves source values,
including relative paths, rather than replacing them with normalized values.
Paths are validated relative to the destination configuration directory.

**Cancel** or **Ctrl+C** exits without creating the configuration or its parent
directories. Nothing is written until successful validation and saving. Existing
files are never overwritten. The wizard does not register or run an experiment,
open an experiment database, or generate reports.

Interactive initialization requires a terminal, including in Docker (use a TTY).
For scripts and redirected input, use `init CONFIG --type KIND` without
`--interactive`. The `--type` option is required in this noninteractive mode.
The interactive flag now opens the wizard instead of the previous editor flow.

Edit the resulting YAML or JSON for subsequent changes. Experiment-specific
settings stay in the configuration rather than in a large collection of CLI
flags. See [Configuration](configuration.md) for schemas and examples.

## Validate, plan, and run

These operations have distinct guarantees:

| Operation | Reads configuration | Discovers calculation components | Reads checkpoint DB | Writes experiment state |
| --- | --- | --- | --- | --- |
| `validate` | Yes | No | No | No |
| `plan` | Yes | Yes | Yes | No |
| `run` | Yes | Yes | Yes | Yes |

`validate` checks the configuration model and path resolution, including whether
selected report templates exist. It does not test database connectivity or
construct statistical criteria and generators. A structurally valid config can
still fail during component resolution or execution.

`plan` resolves component identities and reads saved checkpoint keys. It does
not create database directories, tables, identity claims, registry entries,
execution history, or report files. A missing SQLite file or missing checkpoint
table represents empty progress. An inaccessible or malformed existing database
is an error; it is not silently treated as empty.

The plan table counts **step assignments**, not samples, criterion calls, or
estimated seconds. Several ranges can be grouped into one assignment, and a
fragmented checkpoint population can produce several assignments for one step.
JSON output also contains the ordered step identifiers, preserving repeated
and interleaved steps.

```bash
poetry run experiment plan configs/timing.yaml --json
```

Planning does not guarantee that every external execution dependency is ready.
For example, a power plan resolves calibration identities without calculating or
loading catalog bounds; the computation step resolves the required sources during
execution. Concurrent timing measurements beyond one are currently unsupported
and are rejected by `plan` and `run`.

A plan is a view of current state, not a saved authorization to perform cleanup.
`run` rebuilds it from the current database. In `overwrite` mode, planning includes
cleanup and computes subsequent work against the expected empty state, without
performing the deletion itself.

### Reuse and execution identity

Every accepted `run` creates a new `execution_id`, including reuse runs. With
`run_mode: reuse`, completed compatible checkpoints are reused and missing work
is performed. Repeat `run CONFIG` after a failure to continue missing work.
There is no separate `resume` command.

With `run_mode: overwrite`, the experiment's overwrite step removes its owned
calculation state before recomputation. Registration and execution history are
retained. For built-in sample generation, cleanup and replacement batches
commit together. A failed generation rolls them back. This transaction may
hold the SQLite writer lock for the duration of generation. Later failures
in calculation or reporting do not restore the previous data. Use `reuse` to
continue from committed samples.

Time complexity supports an explicit environment identity on both commands:

```bash
poetry run experiment plan configs/timing.yaml --environment-id laptop-baseline
poetry run experiment run configs/timing.yaml --environment-id laptop-baseline
```

Use the same identity when inspecting data that execution should reuse. Change
it when relevant measurement conditions change. Without this option, the default
identity describes the host, operating system, processor, and Python version.
The option affects timing identity only.

### Critical values before power

Power reuses a compatible null calibration from its shared catalog. If absent,
its computation step generates and saves one through the criterion Monte Carlo
chain using `execute.calibration_min_samples`. An existing source outside the
configured limits remains an error. For explicit control of null samples and
seed, run a separate critical-value experiment first. For example:

```bash
poetry run experiment init configs/critical.yaml --type critical_value
poetry run experiment init configs/power.yaml --type power
poetry run experiment run configs/critical.yaml
poetry run experiment plan configs/power.yaml
poetry run experiment run configs/power.yaml
```

The supplied starters use matching null family, criterion, sample sizes, and
significance level. The power starter generates uniform alternative samples
against a normal null hypothesis. If you change either configuration, maintain
calibration compatibility and the required minimum calibration sample count.

## Registry and named experiments

Configuration paths select files; experiment names select registrations:

```bash
poetry run experiment register configs/timing.yaml
poetry run experiment list
poetry run experiment show timing
```

A registered name is bound to one kind, absolute configuration path, and database
URL. Changing that binding is rejected, including during overwrite. Reading
registration details and history does not require the source configuration to
still exist. `show` reports the attempt with the latest start time, rather than
the largest UUID.

The registry uses `SQLAlchemyExperimentRegistryDAO` and its own ORM table.
The default registry is `~/.pysatl-experiment/registry.sqlite`. Select another
registry with an option **before the command**, or with an environment variable:

```bash
poetry run experiment --registry workspace/registry.sqlite list
PYSATL_EXPERIMENT_REGISTRY=workspace/registry.sqlite poetry run experiment list
```

Use the same registry for commands managing the same experiments. In Docker,
persist it together with configuration and database volumes; see [Docker](docker.md).

### Permanent deletion

```bash
poetry run experiment delete timing
```

The command displays the exact registered target and requires interactive
confirmation, defaulting to No. It deletes all experiment-owned DB records,
including execution history, then the configuration file and registration.
Other experiments, shared calibrations, report files, and the database file
remain. An active run prevents deletion. If deletion fails, the registration
remains for retry and new runs are blocked until cleanup completes.

`delete` has no `--yes` bypass. It differs from overwrite, which retains the
configuration, registration, and history.

## Execution history and configuration recovery

```bash
poetry run experiment runs list timing
poetry run experiment runs show timing EXECUTION_ID
poetry run experiment config export timing --execution EXECUTION_ID --output recovered.yaml
```

Replace `EXECUTION_ID` with the identifier printed by `run`. Both name and ID
are required so that the correct database can be selected and cross-experiment
lookups can be rejected.

The list includes status, start time, and duration for completed attempts. It is
paged in execution identifier order, which is not chronological UUID order.
Details include the validated configuration snapshot, timestamps, report paths,
and a traceback for a failed attempt. A forcibly terminated process can leave
its attempt recorded as `running`; inspection does not alter that record.

Export revalidates the historical snapshot against the current registered
parser and current template availability. It refuses to replace an existing file.
The snapshot retains its original absolute database, template, and output paths.
Export does not register or run it. Review paths and the experiment name before
using the exported file: a new location cannot replace the original registration
under the same name.

Reading absent history returns an empty page and does not initialize a database.
An unavailable existing server database still produces an error. In-memory SQLite
history cannot be recovered after its owning connections have been closed.

## Catalogs

```bash
poetry run experiment catalog types
poetry run experiment catalog criteria --hypothesis normal
poetry run experiment catalog generators
poetry run experiment catalog templates
```

Catalogs describe the installed components; they do not run an experiment or
create storage. Constructor signatures show available parameters, but do not
promise that every combination of generator, hypothesis, and criterion is valid.
Compatibility is checked when planning the selected experiment.

Template names from the catalog can be used as `template: NAME` in report
configuration. Custom templates use `template_path` instead.

## Automation, pagination, and logging

`validate`, `plan`, `run`, `list`, `show`, `config show`, `runs list/show`, and
catalog commands accept `--json`. `config show` always prints JSON, including in
its default interactive presentation. JSON stdout contains one document;
progress and diagnostics use stderr. Errors return a nonzero exit code and a
human-readable stderr message. Execution identifiers are strings in JSON to
preserve all 128 bits when consumed by JavaScript tools.

```bash
poetry run experiment list --json
poetry run experiment runs list timing --limit 20 --json
```

`list` and `runs list` default to 100 records. The JSON envelope contains `items`
and `next_cursor`; supply a non-null cursor as `--cursor VALUE` to read another
page. Human-readable output prints the continuation hint to stderr.

Global logging options go before the command:

```bash
poetry run experiment --log-level DEBUG --log-file experiment.log run configs/timing.yaml
poetry run experiment --version
```

The default log level is WARNING. The CLI sets the root and handler levels.
Logs go to stderr and optionally to a rotating JSON Lines file. Progress output
stays separate. See [Logging and task failures](logging.md) for event fields
and failure counts.

New registry entries and execution snapshots omit passwords embedded in
`storage_connection` and the password, passwd, pwd, sslpassword, access_token
and token query parameters. Configuration display, history display and export
apply the same rule to older snapshots. Previously saved records and files
are not rewritten retroactively.

History lookup and deletion can use credentials from the registered source
when the name, kind and database address still match. To work without the
source file or to use an exported configuration, configure authentication
through the database driver, for example a PostgreSQL password file.
Keep source files and logs private. Custom fields may carry sensitive data.

## Moving from the legacy CLI

Only the current configuration schema is supported. The old package and
`experiment-old` command are not shipped. The previous implementation and its
tests are available in Git history; no legacy reader or automatic configuration
converter is provided. Create a current configuration with
`init CONFIG --type TYPE` and configure it for your experiment.

| Legacy command | New workflow |
| --- | --- |
| `create NAME` | `init CONFIG --type TYPE` |
| `configure NAME ...` | Edit CONFIG, then `validate CONFIG` |
| `show NAME` | `config show CONFIG` for settings; `show NAME` for registration |
| `available-criteria -d FAMILY` | `catalog criteria --hypothesis FAMILY` |
| `build-and-run NAME` | `run CONFIG` |

The new CLI also adds explicit planning, registry management, execution history,
and configuration export. The existing `run CONFIG`, `register CONFIG`, and
confirmed `delete NAME` interfaces are retained.
