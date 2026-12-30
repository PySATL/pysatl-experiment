# Architecture

`pysatl_experiment` separates component assembly, configuration, planning,
execution and persistence. Experiment kinds share lifecycle mechanisms while
supplying their own configuration models, planners and steps. The built-in
providers cover time complexity, critical values, power, efficiency and labelled
sample generation. Register additional providers to extend the framework.

This page describes implementation responsibilities and extension contracts.
Installation and commands are covered in the [CLI guide](cli.md) and
[Quick Start](cli.md#quick-start). Configuration fields
belong in the [configuration reference](configuration.md), study sequences in
[Experiment workflow](experiments.md), and container setup in [Docker](docker.md).

## Module responsibilities

Paths below are relative to `src/pysatl_experiment/`, except `resources/`.

| Module | Responsibility |
| --- | --- |
| `cli/` | Adapt command input and presentation to application services. `cli/interactive/` owns terminal dialogs and navigation. |
| `factory/` | Select concrete implementations and inject dependencies. `CLIApplicationFactory` is the default application composition root. |
| `factory/provider/` | Register each kind's configuration, planning, execution and permanent deletion together. |
| `service/` | Configuration, planners, executors, steps, calculations and report preparation. Abstract contracts live at the package root; implementations are grouped by responsibility. |
| `persistence/` | Abstract DAO and history-reader contracts, records and queries. `persistence/sqlalchemy/` owns ORM mappings, sessions, transactions and SQLAlchemy implementations. |
| `types/` | Validated configuration models, specifications, plans, tasks, keys and results, without execution or storage logic. |
| `context/` | Explicit input data for particular operations, such as `ExperimentRunContext`. |
| `parallel/` | General scheduling and bounded buffering, independent of experiment-specific calculations. |
| `exception/` | Framework exceptions, exported through the package's public API. |
| `loggers/`, `utils/` | Logging and shared helpers. Subsystem-specific rules remain in their subsystem. |
| Repository `resources/` | Configuration and report templates, packaged once under `pysatl_experiment/resources/`. |

Functional packages expose public classes and abstract contracts through explicit
`__all__` exports. Internal dependencies use concrete module imports. Package
imports do not open connections, create runtime objects or register components
as side effects.

### Dependency boundaries

CLI adapters call injected application operations. Services receive replaceable
components through abstract contracts; they do not construct SQLAlchemy DAOs or
issue ORM queries. Providers and factories bind concrete implementations. DAOs
own data access and transactions; planners select work and steps execute it.

`Sample` represents one observation sample. It owns a finite, one-dimensional
float64 array with read-only values and has no dependency on experiments or
storage. Records such as `GeneratedSample` wrap it with keys. Adapters use
`sample.values` at external-library and serialization boundaries. Algorithms
requiring mutation create an explicit working copy. Timing blocks, statistics
and aggregates are separate result types.

## Experiment architecture

![Provider registration, configuration and execution components](diagrams/experiment_architecture.svg)

`ExperimentProviderRegistry` holds one `AbstractExperimentProvider` per kind and
rejects duplicates. Both `CLIApplicationFactory` and the public Python API use
`ExperimentCommandFactory` to bind registered commands to the same registry
and lock settings. The CLI adds progress observers and uses the same providers
for permanent deletion and interactive dialogs. Python's `run_generation`
selects only the `generation_only` handler and does not initialize terminal UI.
Generic dispatch and execution contain no branch for each built-in kind.

`SQLAlchemyExperimentProvider[ConfigT]` reuses configuration and command
composition while keeping three resource scopes separate:

| Scope | Responsibility |
| --- | --- |
| `open_history(config)` | Supply execution history independently of computation setup and cleanup. |
| `open_planner(config)` | Inspect checkpoints without initializing execution storage or computation resources. |
| `open(config)` | Initialize declared execution tables, claim the experiment's database identity and acquire runtime components. |

Concrete providers supply their parser, storage selector, owned tables and
component assembly. `open_components` can acquire additional execution resources,
such as the native criterion catalog. `ExperimentComponentsFactory` adapts the
assembled parser, planner and deferred step builder to
`AbstractExperimentFactory`; a new factory subclass per kind is unnecessary.

The factory supplies available components. The planner determines which steps
are needed and in what order. The executor binds prepared tasks to those steps.
An experiment can omit generation, repeat a step or use a different set of
operations.

## Execution lifecycle

![Registration, durable history and runtime scopes](diagrams/execution_lifecycle.svg)

### Configuration boundary

`ConfigLoader` selects an `AbstractConfigReader` by extension and returns
`LoadedConfig`: an unvalidated `RawConfig` plus the absolute source path.
`ExperimentConfigService` applies an `AbstractConfigPathResolver`, then invokes
the kind's `AbstractConfigParser.parse(raw)`.

The parser validates through Pydantic and returns a concrete
`*ExperimentConfig`. That model is the internal configuration passed to services;
there is no duplicate configuration dataclass. `AbstractExperimentConfig` and
`ConfigModel` hold shared fields and settings without imposing a single
experiment-specific schema.

Path resolution precedes parsing. Relative filesystem paths, including relative
SQLite paths, resolve from the configuration directory. Server database URLs
retain their meaning. Parsers do not read files, discover library components or
construct generators and criteria. Loading and validation do not create
storage, directories or reports.

`ConfigurationDocumentService` shares the loader, writer and provider operations
for initialization and snapshot export. Interactive editing keeps unfinished
source values in `ConfigurationDraft`, validates through the same chain and
preserves source-relative paths. Component catalogs supply discovery hints;
runtime compatibility is resolved separately.

### Registration, history and resource ownership

`ConfiguredExperimentRunner` validates the configuration and reserves the name
through the registry execution scope. It opens history, allocates `execution_id`
and commits a `running` record before acquiring computation components. The
record captures the name, kind, source path, validated configuration snapshot
and start time. If history cannot be started, execution does not begin.

Inside the runtime scope, the runner obtains the planner and step map, prepares
the plan and executes it. It collects report paths and closes runtime resources
before recording success. Runtime construction, execution and cleanup failures
are recorded through the still-open history scope. Run start and completion
use independent transactions. Pending step rows are inserted in pages of up to 500 positions before work starts.

Completion records `succeeded` or `failed`, finish time, report paths or traceback.
Errors expose the allocated execution identifier. Abrupt process termination can
leave the committed record `running`. Reuse and overwrite preserve attempts;
only permanent deletion removes the experiment's execution history.

The sequential executor reports transitions through the run's plan callback.
SQLAlchemy stores one row per execution and plan position in
`experiment_execution_step`. The caller counts observed processor outcomes
within the active step and saves the totals at its terminal transition.
See [Logging and task failures](logging.md) for recovery semantics.

### Planning and execution

`AbstractExperimentPlanner` receives the typed configuration and reads saved
state through persistence contracts. Its output is an `ExperimentPlan` of ordered
`ExperimentPlanItem` objects, each containing a `step_id` and a task. Plans
describe ranges and identities, not observation payloads. The representation
allows future dependency metadata without imposing a fixed pipeline.

`ExperimentPlanBuilder` captures repeatable assignment segments;
`PlanItemSequence` composes them without copying task objects. Built-in prepared
plans retain no checkpoint-reader sessions. Streams of up to 1,024 entries
stay in memory. Larger generation and measurement streams use pages of 1,024
entries in private temporary files, with a separate offset index for random
access. Their size on disk grows with checkpoint fragmentation. The builder
writes only process-local objects and never opens user-provided plan files.
Extensions using large snapshots must supply serializable metadata. Use
`with planner.plan(config) as plan` to release pages after inspection or execution.
Planning failures close partially built snapshots.

Planning does not mutate stored state. An overwrite plan includes an explicit
deletion task and computes later assignments against the expected cleared state.
`SequentialExperimentExecutor` checks step registrations before executing tasks
in plan order. Steps execute their assignments without planning other steps.

A planner may mark an initial group of assignments with
`ExperimentPlanBuilder.seal_atomic_prefix()`. The provider supplies the transaction
scope. The SQLAlchemy generation planners use this for overwrite cleanup and
replacement samples. DAO writes flush each batch into the same transaction.
Step history is published after commit or rollback so a second SQLite writer
cannot block the group. Rolled-back positions are marked failed. Calculations
and report publication run after this transaction has committed.

Inspection uses the same planner assembly in a separate scope. For SQLite,
`SQLAlchemyInspectionSessionFactory` reads existing files in read-only mode and
uses an empty transient connection when the file is absent. Inspection creates
no persistent schema, directories, identity claims or history entries. Inspection
DAOs treat absent tables as empty; execution uses strict schema behavior.
Server connections must already be accessible; storage errors propagate.

### Batch processing and parallel work

`BatchRunner` implements reader → optional processor → writer. Readers and
writers stay in the caller; a supplied `Scheduler` can execute independent
processing tasks with bounded pending work. `BufferedSaver` writes accumulated
results in configured batches. Steps can use other mechanisms when appropriate,
such as a single scoped deletion query.

The planner includes the sampling purpose in each indexed series ID.
`GenerationStep` verifies that ID and uses it to generate each sample by
size and index. Calibration, power evaluation, timing and Bahadur null
simulation use separate streams. Criteria within a scenario share observations.
Execution IDs, worker counts, batch boundaries and requested counts do not
affect the stream. Labelled generation keeps its own versioned series IDs
and separate parameter and observation streams.

`service.generation.GeneratedSampleReader` streams a bounded interval for one
experiment, series and size. Its `read()` method and iteration share a position.
By default it requests observations without metadata. With `labelled=True`
it requests `LabelledSample` records, including parameters and seeds.
Both paths validate the full key sequence before releasing each page and raise
`SampleIntervalError` (a `ValueError`) on gaps, duplicates or unexpected keys.

Worker contexts are created once per worker. Process factories, tasks and results
must be serializable; sessions remain owned by persistence operations.
Parallelism is configured within steps, not by starting all dependent steps at
once. Time-complexity measurement uses isolated process sessions with a single
active measurement. Reports execute sequentially.

Bounded sample processing does not imply constant memory for metadata or
external operations. Measurement assignment indexes retain range metadata.
Reports retain aggregate records and chart curves, rather than raw observations.
The criterion library requires a whole statistic population for catalog
operations. The provider injects the batch runner factory into the prepared
statistic resolver. `catalog_max_statistics` bounds its result list. On 64-bit
CPython, budget roughly 32 MiB per million floats for a list and its values,
plus the library's working copies, batch buffers and workers. A smaller read
batch reduces sample memory but does not shrink the final population.

### Scoped execution progress

`AbstractProgressObserver.open` returns an `AbstractProgressScope` with separate
notifications for accepted work (`advance`), confirmed persistence (`persisted`)
and opaque phases (`phase`). Scope exit finalizes status without forcing
unfinished counters to their totals.

`ProgressExperimentExecutor` observes plan assignments while preserving the
wrapped executor's ordering and validation. `BatchProgressObserver` adapts batch
notifications; a writer callback alone does not imply a committed transaction.
Steps confirm persistence after the relevant DAO or library operation completes.

`RichProgressObserver` is a presentation adapter supplied during composition.
`NullProgressObserver` supports standalone use. Observers remain in the parent
process and do not enter timed statistic calls. Rendering is throttled and
synchronous; it still contributes to parent-side overhead.

## Persistence and durable results

![Current registry and experiment tables](diagrams/database_schema.svg)

The user registry and experiment databases have independent schemas and
lifecycles. Dashed arrows show logical references, not declared SQL foreign keys.
`SQLAlchemyExperimentRegistryDAO` maps the registry through
`ExperimentRegistrationORM`. Result access uses abstract DAO contracts and their
SQLAlchemy implementations. Services receive records and queries, not live ORM
sessions.

### Experiment schema version

The packaged Alembic environment under `persistence/sqlalchemy/migrations`
contains one baseline, `0001_initial`. It owns the `alembic_version` marker
in the experiment database or active PostgreSQL schema. Use a separate schema
if another application already owns that table. The user registry, lock
databases and criterion catalog keep their own lifecycles.

`SQLAlchemySchemaManager` runs the baseline on a connection supplied by the
application. The first history scope requests only execution, step and scope
tables. At the current revision, each provider can add its missing tables
and the shared identity table without rerunning the migration. Extensions
can supply their own SQLAlchemy metadata. A revision identifies the schema
format and does not imply that every provider has been used. SQLite uses
an immediate transaction and PostgreSQL a transaction-scoped advisory lock
to serialize initialization. Failed initialization rolls back its DDL.

`validate` reads configuration only. Planning and history inspection check
compatibility without creating tables. Execution, recovery and deletion
reject unversioned experiment tables, the retired `labelled_sample` table,
empty or unknown revision markers and missing required columns in existing
managed tables. Unrelated tables can coexist in the same database.

Pre-release databases have no supported upgrade path. Preserve the old
database and configuration for export using the original build. Choose
a fresh database and a new experiment name or a separate registry. Never
stamp a legacy database as current. Overwrite and deletion preserve the
version marker.

### Labelled sample access

The `generation_only` provider supplies a `LabelledSeriesResolver` to the
planner and the Python reader. Both use the same resolved generator defaults,
seed and sorted uniform bounds to select a series. The resolver validates both
endpoints before overwrite. Reading a completed series requires no plan.
The series identifier excludes sample counts, sizes and execution batch settings.

For Python reads, `GenerationOnlyExperimentProvider.open_samples(config)` owns
the inspection session manager and supplies a `LabelledSampleReadService`.
The service validates the size filter and page limit, resolves the series once
and passes one bounded query per requested size to `GeneratedSampleReader`.
Exhausting or closing the public iterator releases the inspection resources.
This path creates no experiment registration, execution history or schema.

All sample producers share `generated_sample` and its composite primary key.
For `generation_only`, each row also stores `distribution_type`, `parameters`
and `sample_seed`. A check constraint requires all three fields together or
all three SQL NULLs. `AbstractGeneratedSampleDAO` exposes key-only pages, observations without
metadata and fully labelled samples through `read_keys_batch`, `read_batch`
and `read_labelled_batch`. The last operation requires a bounded series and size.
The `generation_only` planner and overwrite step use `labelled_only=True` on
`GeneratedSampleQuery` to exclude unlabelled rows from checkpoints and deletion.
Repeating a write is safe only when both observations and labels match.

A name identifies its experiment kind, configuration path and database in the
registry. `experiment_identity` also fixes the kind for that name in the result
database. Overwrite retains both registrations. A name cannot change kind until
permanent deletion completes.

### Locks and deletion boundaries

`SQLAlchemyExperimentLock` implements `AbstractExperimentLock` with a dedicated
SQLite exclusive transaction through SQLAlchemy. Its lease connection is
separate from short registry transactions, so unrelated names are not blocked
for the duration of a run. Process termination releases the lease. Active
execution excludes a competing run, recovery or deletion of the same name.

The lock database persists a random UUID before granting its first lease.
The registry combines it with the registration UUID to identify the recovery
scope. The history DAO saves that scope in `experiment_execution_scope` in
the transaction that starts a registered attempt. Recovery skips attempts without a recorded
scope because their ownership cannot be verified.
`ExecutionRecoveryService` holds the same name lock through the history
transaction. A conditional update checks each selected attempt is still
running before updating its steps. A conflict aborts the transaction.
There is no background writer or timeout for long steps.

Overwrite is a planner-selected step with an explicit cleanup scope. For time
complexity, `TimeComplexityDeletionStep` delegates to
`TimeComplexityDeletionFacade`. Permanent deletion is coordinated separately by
`ExperimentDeletionFacade`: owned database rows first, then configuration file
and registration, after caller confirmation. It does not acquire computation
components or validate a full experiment configuration.

Database commits and filesystem deletion are not one atomic transaction. Failed
deletion retains the registration in a retryable deleting state and blocks new
runs. Shared library catalogs, reports and the database file survive permanent
deletion. Providers declare owned tables; shared catalogs are excluded. The
default registry derives a shared cleanup handler from built-in declarations to
remove stray rows under the same globally unique name.

### Experiment-specific result ownership

| Kind | Durable state and computation boundary | Step diagram |
| --- | --- | --- |
| Time complexity | `generated_sample` retains observations; `time_complexity_result` stores raw timing blocks under exact measurement identities. Reports aggregate saved timings. | [Time complexity](diagrams/time_complexity_flow.svg) |
| Critical value | `PreparedStatisticDistributionResolver` supplies sample statistics to the library without another Monte Carlo simulation. `critical_value_reference` links work identities to immutable library calculations; sources and bounds belong to the library. | [Critical values](diagrams/critical_value_flow.svg) |
| Power | `PowerCalibrationService` restores or durably freezes bounds before statistic processing. `power_calibration` retains bounds and provenance; `power_result` stores binomial counts. The bind_power_results step streams references and resolved series metadata into `power_execution_result` in one transaction before reports. Reuse creates new references to existing counts. Overwrite clears references and checkpoints while preserving history. | [Power](diagrams/power_flow.svg) |
| Efficiency | Hodges–Lehmann reads the latest successful power execution through its saved bindings and checks the source before and after reading each curve. Bahadur plans quantile thresholds and indexed null trials, storing counts in `efficiency_p_value`. Both store estimates and provenance in `efficiency_result`. | [Efficiency](diagrams/efficiency_flow.svg) |
| Generation only | `generated_sample` stores observations, effective distribution parameters and seeds. The experiment ends after generation. | [Configuration](configuration.md#labelled-sample-generation) |

Power calibration resolution reuses a library source or simulates a missing one
through `AbstractCalibrationResolver`. Planners do not call catalog operations
that can write a cache. Frozen bounds and completed aggregates are reused;
incomplete aggregates are recalculated from retained samples. See
[Criterion caching](criterion_caching.md) for the native integration boundary.

Library catalog writes and experiment reference writes use separate transactions.
A failed local reference write can leave an unreferenced library archive; retry
can finish the reference without deleting the archive. Reports read saved
references and frozen results, rather than substituting current catalog rows or
performing calculations to repair missing results.

### History reads and report publication

`AbstractExperimentExecutionReader` exposes read, latest and paginated history
operations. `AbstractExperimentExecutionDAO` adds start and finish. Inspection
services receive reader contracts and do not initialize history storage. History
lookups enforce experiment ownership, and listing uses bounded pages.

Report components prepare estimates, labels and charts, then delegate strict
template loading and file publication to `JinjaReportPublisher`. HTML is streamed
to a temporary file; HTML/PDF publication replaces the destination only after
successful rendering or conversion, and cleans up temporary HTML.

`ReportArtifactPathResolver` scopes artifacts by execution identifier and report
identity. The runner passes `execution_id` into deferred step construction so
new attempts do not replace reports referenced by earlier history. Each
configured template has its own report task. Reconstruction reads durable
results, without a mutable cross-step result holder. Aggregate tuples and chart
data scale with selected series and levels.

## Extension points

Extensions reuse the lifecycle through replaceable contracts and explicit
registration. They need not adopt the built-in step sequence or full
configuration schema.

| Extension | Contract and composition point |
| --- | --- |
| Experiment kind | Register one `AbstractExperimentProvider` in `ExperimentProviderRegistry`. It supplies command operations, deletion and an optional configuration flow. |
| SQLAlchemy-backed kind | Subclass `SQLAlchemyExperimentProvider`; implement `kind`, `create_config_parser`, `storage_connection`, `owned_tables` and `assemble`. Reuse `ExperimentComponentsFactory` for assembled components. |
| Additional runtime resources | Override `open_components` while keeping `open_history` independent. Steps receive the execution identifier for report scoping. |
| Step or step combination | Implement `AbstractExperimentStep`, expose it in the factory's step map and let the kind's planner produce its assignments and dependencies. |
| Storage implementation | Implement persistence contracts and bind them in a provider. Non-SQLAlchemy backends can implement `AbstractExperimentProvider` with their own resource scopes and deletion adapters. |
| Configuration format | Supply `AbstractConfigReader` implementations to `ConfigLoader` and serializers to `ConfigDocumentWriter` through `CLIApplicationFactory`. |
| Path rules and validated schema | Supply `AbstractConfigPathResolver` and `AbstractConfigParser` for the kind, with its own `AbstractExperimentConfig` subclass. |
| Report templates | Add built-in resources or use resolved custom template paths. Keep multiple report definitions and inject the required renderer/converter. |
| Interactive creation | Supply `create_configuration_flow` and shared or custom dialogs through the provider. `AbstractWizardUI` isolates terminal presentation. |
| Progress presentation | Inject an `AbstractProgressObserver` factory without changing calculations or task ordering. |

SQLAlchemy providers declare owned tables in safe deletion order; common history
and identity tables are added by the base provider. Sample storage is optional,
not mandatory for every kind. Custom assemblies can inject a shared deletion
handler when multiple providers need a union of owned tables.

The [custom experiment guide](custom_experiment.md) gives a complete provider
example. [Diagram sources and regeneration](diagrams/README.md) document how to
keep component, lifecycle and storage views synchronized with implementation.
