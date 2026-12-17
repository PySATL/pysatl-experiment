# Architecture

For command syntax and user workflows, see the [CLI guide](cli.md).

For the opt-in criterion chain that reads a stored null distribution or runs and
persists Monte Carlo before caching critical bounds, see
[Criterion caching](criterion_caching.md).

> Only configurations for the current `pysatl_experiment` architecture are supported.
> Run them with `poetry run experiment run CONFIG`. The previous implementation
> and its tests are available in Git history; the old package and CLI are not shipped.
> Legacy configuration compatibility and automatic conversion are not provided.
> Default checks target the current package and `tests`.


## New time complexity runner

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
Use a new identity when relevant execution conditions change. Other experiment
kinds can register their own lifecycle handlers; the new CLI currently registers
time complexity, critical values and power. Docker uses the same `experiment` CLI by default.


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

Providers assemble replaceable components; planners own step order and executors
dispatch prepared tasks. The registry supports additional experiment kinds.
See [diagram sources and regeneration](diagrams/README.md).

### Execution lifecycle

![Registration, durable history and runtime scopes](diagrams/execution_lifecycle.svg)

The accepted run is recorded before runtime components are opened. History stays
available while runtime setup, execution and cleanup can fail. Read-only plan
inspection uses a separate scope and does not initialize execution storage.

### Storage schema

![Current registry and experiment tables](diagrams/database_schema.svg)

Dashed arrows show selected logical references, not SQL foreign keys. The registry
stores configuration and database locations; experiment tables retain identity,
history, observations and kind-specific results. The criterion library owns its
catalog and immutable calculation archives. Lock coordination files are omitted.

### Implemented time complexity step flow

![Time complexity planning and execution steps](diagrams/time_complexity_flow.svg)

[Editable SVG diagram](diagrams/time_complexity_flow.svg).

The planner reads existing checkpoint keys and prepares tasks before execution.
Overwrite adds deletion first and plans later work against the expected empty
state. The executor then runs deletion, missing sample generation, isolated
timing measurements, and sequential report tasks. Reuse fills only missing
sample and timing checkpoints. Multiple configured reports remain separate
tasks. Sample and timing tables can reside in one database.

### Critical-value step composition

![Critical-value experiment flow](diagrams/critical_value_flow.svg)

[Editable SVG diagram](diagrams/critical_value_flow.svg).

The plan contains generation, `CriticalValueExperimentStep`, and sequential report
assignments. Scoped overwrite deletion is a separate conditional pre-step.
The calculation step delegates to `CriticalValueCalculationService`.
`PysatlCriticalValueService` supplies generated samples to the native library
through a resolver that evaluates the criterion in bounded batches. The library
owns distributions, bounds, and archives; experiment storage contains only
references. See the [criterion integration](criterion_caching.md).

### Power step composition

![Power experiment flow](diagrams/power_flow.svg)

[Editable SVG diagram](diagrams/power_flow.svg).

The plan contains generation, `PowerExperimentStep`, and sequential reports,
with optional scoped overwrite deletion. Internally `PowerCalibrationService`
first restores experiment-owned frozen bounds. For a new calibration,
`AbstractCalibrationResolver` connects to the criterion chain: reuse the catalog
source, or run Monte Carlo only if absent, persist the accepted source, and cache
bounds. The service durably freezes each calibration before statistic processing.
`PowerCalculationService` reads saved samples in pages, evaluates the criterion
in optionally parallel batches, and saves rejection aggregates. Intermediate
statistics are not persisted. Completed aggregates are reused; an interrupted
aggregate is recalculated from retained samples.

An undersized or oversized existing calibration remains an error; it is not
silently replaced. New simulations use `execute.calibration_min_samples` values,
bounded by `catalog_max_statistics`. Simulation failures propagate. On retry,
saved library sources, frozen bounds, and completed aggregates remain reusable.

### Efficiency step composition

![Efficiency analysis of saved power results](diagrams/efficiency_flow.svg)

Efficiency planning selects a successful power execution and validates its source
curves. The plan contains optional deletion of owned estimates, calculation tasks
and sequential reports. It does not generate observations. Source power data and
its frozen calibration survive efficiency overwrite and deletion.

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

The new `critical_value` handler uses the same loading, path resolution,
execution service and CLI as time complexity. New examples are
`configs/critical_values/normal_critical_value.yaml` and its JSON counterpart.
The older plural `normal_critical_values.json` is archived under
`experiment_example/legacy/critical_values/`. It uses an unsupported schema and
is not a duplicate JSON representation of the current example.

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
bounded sample processing. Samples are saved in atomic batches. Scalar statistics
are evaluated through criterion and passed directly to the native service;
there is no intermediate statistic table. Reuse retains generated samples.

`PreparedStatisticDistributionResolver` supplies the native `DistributionService`
without another Monte Carlo simulation. The library owns source persistence,
quantiles, critical-bound caching, and immutable archives.
`execute.catalog_max_statistics` bounds the complete scalar population required
by the library. Sample paging does not make this final operation streaming.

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


## Critical-value storage responsibilities

The planner discovers missing sample ranges through read-only persistence APIs.
`PreparedStatisticDistributionResolver` validates the assigned range, reads samples
in pages, and calls the native criterion. Statistics remain transient until the
library persists its distribution. `PysatlCriticalValueService` delegates bounds
and historical reads to `DistributionService`. Runtime owns both database resources.

## Расчёт мощности в новой архитектуре

`PowerExperimentProvider` связывает конфигурационный парсер, собственный планировщик,
шаг генерации, единый `PowerExperimentStep`, удаление и отчёты.
Фиксация калибровки и расчёт статистик выполняются внутри вычислительного шага. Общий исполнитель не содержит ветвлений по `power`.
`CheckpointRangePlanner` читает ограниченные окна ключей и объединяет соседние
пропуски, чтобы не создавать новый процессный пул на каждую страницу чтения.

Планировщик не обращается к операциям каталога, способным записывать кеш. Сервис
`PowerCalibrationService` использует `AbstractCalibrationResolver` и сохраняет
калибровку через `AbstractPowerResultDAO`. Отсутствующее распределение рассчитывается
Монте-Карло и сохраняется через композитную цепочку критерия. Адаптер каталога переиспользует транзакции,
проверку версии и кеш `DistributionService` из `pysatl-criterion`. Ограничение числа
статистик применяется SQL-запросом до декодирования массива, включая повторные попытки
при обновлении источника. Расчёт квантилей с учётом повторов выполняет сама библиотека.

`power_calibration` хранит зафиксированные границы, точный уровень значимости,
идентичность критерия и число калибровочных симуляций. `power_result` хранит компактные
биномиальные счётчики; ключ включает описание серии выборок, критерий и снимок калибровки.
Повторные записи идемпотентны, конфликт откатывает всю пачку. Операции очистки
ограничены именем эксперимента и не затрагивают общий каталог.

Расчёт мощности читает выборки порциями, вызывает критерий и сохраняет итоговые
счётчики. Промежуточные статистики в БД experiment не записываются. При прерывании
незавершённый агрегат пересчитывается из сохранённых выборок. DAO хранит результаты;
решения об отклонении гипотезы выполняются в вычислительном сервисе.

## Durable results between steps

All three experiment kinds exchange calculation results through persistence.
Time complexity saves measurements and aggregates them when reporting. Power
saves frozen experiment-owned calibrations and binomial counts; reporting reads
these exact records and derives power and Wilson intervals. Critical value
stores references to immutable library calculations; the library owns sources
and critical bounds. Reports remain stable after catalog replacement or removal.

`PowerReportTask` and `CriticalValueReportTask` select explicit series and
significance levels, including exact statistic populations. Missing results are
errors; reporting does not run calculations or substitute current catalog rows.
Steps can be assembled again after runtime disposal and reports can be rebuilt
without executing generation or computation. This does not add a separate CLI
command for report-only execution.

`PowerRunContext`, `CriticalValueRunContext`, and `RunStateHolder` are removed.
The general `ExperimentRunContext` still supplies a configuration source to the
run service. Each power and critical-value report reads one compact result at a
time and collects aggregate estimates into an in-memory tuple for repeated
template passes. Charts retain curve data, not per-observation arrays. The
shared catalog's whole-array publication remains limited by
`catalog_max_statistics`.

## Durable execution history

An experiment is identified by its name; every accepted execution has a distinct
`execution_id`. `ConfiguredExperimentRunner` validates configuration and reserves
the name, then opens history through `AbstractExperimentRuntimeFactory.open_history`.
It commits an `ExperimentExecution` with status `running` before opening the
experiment runtime, constructing a plan, or executing any steps. Runtime factories
provide a separate history resource scope, so runtime setup and disposal failures
can also be recorded.

`experiment_execution` stores the experiment name and kind, absolute source path,
validated configuration JSON with resolved paths, UTC start and finish timestamps,
status, successful report paths, and the traceback for a failed attempt. Each
history transition uses an independent transaction. The result and any
`ExperimentExecutionError` expose the same preallocated identifier; the exception
retains the original cause. History reads use `AbstractExperimentExecutionDAO`
with bounded, experiment-scoped pagination.

The runner passes its preallocated `execution_id` to `create_steps`. Built-in
report components share `ReportArtifactPathResolver`, which names files
`NAME-REPORT_ID.html` or `.pdf` directly in each report's `results_path`.
`REPORT_ID` is a deterministic 20-character SHA-256 prefix derived from the full
execution identifier, experiment name, template path, and report mode. The compact
name distinguishes same-named templates from different directories; execution
history keeps the full identifier and artifact path. Existing files keep their
names and remain accessible through their recorded history paths. Reuse and overwrite generate new
report artifacts and preserve files referenced by previous history entries.
Standalone component callers can supply an execution identifier; omitting it
allocates a fresh artifact scope for the newly constructed report component.
Custom factories receive the same identifier and should pass it to their report
components. Existing atomic HTML/PDF replacement applies within that scope.

Normal completion updates the record to `succeeded`; exceptions and caught
interruptions update it to `failed`. A forcibly terminated process leaves its
committed `running` record for diagnosis; it is not silently marked successful or
removed on the next run. New attempts always receive new identifiers. Reuse and
overwrite preserve all previous attempts, while permanent deletion removes the
experiment's history together with its owned data.

Invalid configurations and rejected name reservations do not start an execution.
If history storage is unavailable, the experiment does not start. If persisting
an outcome fails, its existing history record remains and the raised error
includes the execution identifier. History follows the configured database's
lifetime: in-memory SQLite cannot provide durable history across processes.

## CLI command composition and read-only inspection

`create_cli` accepts an application factory returning `CLIApplication`. Command
modules adapt Click input and presentation to injected operations. They do not
construct criterion instances, calculate results, or issue ORM queries.

`ExperimentProviderRegistry` registers each kind once through an
`AbstractExperimentProvider`. A provider supplies command operations and complete
owned-data deletion together. `CLIApplicationFactory(providers=...)` builds both
from this same registry; duplicate kinds are rejected. CLI command adapters and
the generic execution lifecycle contain no branches for built-in kinds.

`SQLAlchemyExperimentProvider[ConfigT]` is reusable resource and command composition
for SQLAlchemy-backed kinds. It supplies separate history, inspection, and
execution scopes. Each concrete provider supplies its parser, storage selector,
owned tables, and component assembly. Additional resources, such as the native
criterion catalog, are acquired only through `open_components` during execution.
The same planner assembly is used for inspection and execution. Inspection DAOs
explicitly treat absent tables as empty; execution uses strict schema behavior.

`open_planner` uses `SQLAlchemyInspectionSessionFactory`, which opens existing
SQLite files in read-only URI mode and uses an empty transient connection for a
missing file. It creates no tables, directories, identity claims, or history
entries. Server connections must already be accessible. Storage errors propagate.
Overwrite inspection follows each planner's existing empty-state rules.

Providers implement the existing runtime contract so the lifecycle records
`running` before component setup and records failures after setup or disposal
errors. `open_history` remains independent of computation resources.

`ExperimentInspectionService` depends on registry and history-reader contracts.
`SQLAlchemyExecutionHistoryReaderFactory` reads existing history without schema
initialization. Registry and history lists use bounded pages. `latest` selects
by start timestamp, while history pagination retains its stable identifier
ordering. Execution lookup checks the requested experiment's ownership.
Configuration export revalidates the saved snapshot and exclusively creates a
JSON or YAML file through `ConfigDocumentWriter`, whose serializers are
replaceable. Starter configurations are packaged once under
`resources/experiment_templates/` using the existing resource bundling mechanism.

The application keeps Python 3.10 support and the existing Poetry, Ruff, and
mypy checks. The previous implementation is available in Git history.


## Registry persistence and execution locks

`AbstractExperimentRegistryDAO` is implemented by `SQLAlchemyExperimentRegistryDAO`.
`ExperimentRegistrationORM` maps the user registry's `experiments` table; registry
initialization creates only this table, independently of result database schemas.
Reads use a read-only SQLAlchemy connection and do not initialize missing storage.
Each operation owns and closes its sessions and engine.

`SQLAlchemyExperimentLock` implements `AbstractExperimentLock` using a dedicated
SQLite exclusive transaction through SQLAlchemy for each experiment name. Lease
connections use `NullPool` and remain open only while the operation owns the lock.
The lock stays separate from short registry transactions so a long experiment
does not block unrelated experiment names. Process termination releases the lease.
`PYSATL_EXPERIMENT_LOCK_DIRECTORY` still selects shared Docker lock storage.
There are no direct `sqlite3` registry adapters or separate `persistence/sqlite` package.

## Shared configuration operations

`CLIApplicationFactory` owns the loader, writer, provider registry, and
application services. `ConfigurationDocumentService` creates and exports
validated documents using these shared dependencies. Interactive editing uses
`ConfigLoader.read`, so it selects the same reader as file loading; CLI adapters
never select JSON versus YAML themselves. The same loader reaches registration
and deletion checks. `ExperimentRegistrationService` returns the canonical
record returned by the registry, including its existing registration identifier.

A custom reader/serializer can be supplied through `ConfigLoader` and
`ConfigDocumentWriter` in `CLIApplicationFactory`. Kind-specific path rules
implement `AbstractConfigPathResolver`. `ExperimentConfigService` accepts that
contract, and `ConfiguredExperimentCommandHandler` and `ConfiguredExperimentRunner`
can share an injected configuration service. SQLAlchemy providers accept a
`path_resolver` individually; other providers can compose their own typed
configuration service without imposing the built-in configuration structure.

## Prepared work snapshots and resource lifetime

Planners consume checkpoint readers while their inspection sessions are open.
`ExperimentPlanBuilder` captures missing-interval assignments as in-memory tuples.
`PlanItemSequence` composes these segments without copying task objects. Plans
contain range metadata, not observations, and retain no source DAO sessions.
Memory scales with configuration dimensions and the number of missing intervals;
heavily fragmented checkpoints can therefore produce large plans.

Prepared plans remain repeatable. Measurement readers group assignments;
`MeasurementRepeatRangeIndex` sorts and aggregates repeat-boundary events in
memory, while sample loading remains batched. JSON plan
output streams long step-order arrays. The plan context manager remains available
for consumers of the execution API.

`SQLAlchemyExperimentProvider.open_planner` owns an inspection session scope and
passes its session manager to `assemble(..., inspection=True)`. Each provider
selects its required DAOs; no mandatory set of sample or result tables is imposed.

## History reads and report publication

`AbstractExperimentExecutionReader` exposes only read, latest, and paginated
history operations. `AbstractExperimentExecutionDAO` extends it with start and
finish operations. Management services receive the reader contract; the execution
lifecycle receives the writable DAO contract.

`JinjaReportPublisher` shares strict template loading, streamed HTML rendering,
temporary file cleanup, and HTML/PDF publication. Specialized report components
prepare their own data, labels, and charts, then delegate file publication.
Multiple templates and execution-specific artifact names remain supported.

### Report records

Report steps keep aggregate estimates in in-memory tuples for repeated reads by
labels, charts, and templates. Memory scales with the selected series and
significance levels, rather than the number of observations. Plans, measurement
assignment indexes, and report record collections create no temporary storage.

### Adding an experiment with one provider

For a SQLAlchemy-backed experiment, implement one
`SQLAlchemyExperimentProvider[YourExperimentConfig]` subclass:

- `kind`, `create_config_parser`, and `storage_connection` describe configuration;
- `owned_tables` declares all owned data in foreign-key-safe deletion order;
- `assemble` binds the planner and deferred step construction;
- `open_components` optionally owns extra execution resources;
- `create_draft` optionally provides a custom starter document;
- `create_configuration_flow` optionally supplies an interactive configuration dialog.

Return `ExperimentComponentsFactory` from assembly to reuse the existing
execution contract without introducing another concrete factory. Step builders
receive `execution_id` for report artifact scoping. Keep computation and planning
rules in services, steps, and planners. No fixed step sequence or single-report
assumption is introduced. `TimeComplexityExperimentFactory` remains available as
an injectable low-level component composer; new kinds do not need an equivalent.

Register providers once:

```python
CLIApplicationFactory(
    providers=ExperimentProviderRegistry([
        TimeComplexityExperimentProvider(),
        CriticalValueExperimentProvider(),
        PowerExperimentProvider(),
        YourExperimentProvider(),
    ]),
)
```

There is no per-kind runtime factory, command-registry factory, deletion factory,
or central schema list to extend. The SQLAlchemy base creates only declared
owned tables and the common history and identity tables. Sample tables are
opt-in through `owned_tables`. Other storage backends implement
`AbstractExperimentProvider` with their own resource and deletion adapters.

Permanent deletion does not validate a full experiment configuration or acquire
computation components. `ExperimentDeletionFacade` still coordinates database
cleanup, configuration deletion, and registry removal, preserving retry and
locking behavior. Shared catalog tables, reports, and database files are retained.

The default built-in registry derives a shared atomic cleanup handler from all
built-in providers' table declarations. This preserves removal of stray records
under the same globally unique name across built-in tables. Custom provider
assemblies may inject a shared `deletion_handler` when they need the same union
of owned tables; otherwise each provider deletes its declared tables plus common
history and identity. Explicitly declare all owned tables, including checkpoints,
and exclude shared external catalogs.


## Scoped execution progress

`AbstractProgressObserver.open(description, total=..., unit=...)` returns a scoped
`AbstractProgressScope`. Components call `advance(count)` when results are
accepted by the parent, `persisted(count)` after confirmed transactions, and
`phase(description)` for opaque operations. Context exit finalizes success,
failure, or cancellation; it does not force unfinished counters to their totals.
Scopes have independent identities, including during parallel work.

`CLIApplicationFactory` supplies one observer per kind's command adapter through
its `progress_factory` dependency. Providers bind that observer into their
execution components without mutating the registered providers. The generic
`ProgressExperimentExecutor` observes completed plan assignments while the
wrapped executor retains ordering and preflight validation. Step decorators do
not replace the original report objects used by execution history.

`RichProgressObserver` is the presentation adapter: stderr output, synchronized
counter updates, and throttled synchronous refreshes without a background thread.
Only active scopes are retained, keeping state bounded by concurrent operations.
`NullProgressObserver` provides the default for standalone components. Disable
presentation in an application with:

```python
from pysatl_experiment.factory import CLIApplicationFactory
from pysatl_experiment.service.progress import NullProgressObserver

application_factory = CLIApplicationFactory(progress_factory=NullProgressObserver)
```

`BatchProgressObserver` adapts existing `AbstractBatchObserver` notifications to
scope completion. `written()` deliberately does not imply persistence because a
writer can update an in-memory accumulator. Generation explicitly declares that
its bound DAO writer commits. Measurement writes notify after the DAO returns;
power notifies the represented sample count after its aggregate commits; critical
values confirm a series after library calculation and reference persistence.

Observers are never sent to worker processes. Existing result delivery drives
updates in the caller; threaded notifications are safe under the observer's lock.
Measurement notifications and rendering occur outside the timed statistic calls.
They still add parent-side overhead, which matters for total throughput.

Opaque library operations expose phases instead of fabricated percentages.
Report components expose data preparation, chart construction, HTML rendering,
and PDF conversion. The existing standalone `ProgressBarBatchObserver` and
`BatchRunnerFactory(show_progress=True)` remain optional batch-only utilities;
built-in provider execution uses the shared observer instead.


## Interactive configuration

`cli/interactive/` owns terminal presentation and configuration navigation.
`AbstractWizardUI` separates prompts from the Questionary adapter, which owns
terminal checks and cancellation. `ConfigurationWizard` coordinates provider
selection, editable source drafts, section navigation, preview, and saving.
Experiment-specific flows compose the shared generation, scenario, and report
dialogs; they do not execute experiment steps.

`CLIApplicationFactory` binds the UI, component catalog, document service, and
flows collected from `ExperimentProviderRegistry`. Providers supply dialogs via
`create_configuration_flow()`, so another kind can use an entirely different set
of sections without modifying the wizard or adopting the built-in schema.
The method defaults to `None`; providers without a dialog retain noninteractive
initialization and receive an explicit error if interactive creation is requested.
Imports of concrete terminal components are deferred to application composition.

`ConfigurationDraft`, in `types/configuration`, represents unfinished source
values rather than duplicating a validated experiment model. Each section edits
an independent snapshot; a section error discards that section's incomplete
changes. Successfully edited values persist across navigation. Input conversion
errors retry the individual field. Final configuration validation failures keep
the draft available in the review menu.

The review actions dispatch edits, preview, and save. Navigation does not require
an undo-command hierarchy: section snapshots provide isolated edits. A future
full undo history can wrap document mutations in commands without changing the
UI contract or the configuration parsers.

`ConfigurationDocumentService` supplies starter source values, renders through
registered serializers, and validates through the existing loader, provider path
resolver, and parser before exclusive file creation. Output format extensions
and custom path resolution therefore apply equally to both initialization modes.
The wizard retains relative source paths, while validation uses the absolute
destination path. It never opens calculation components or persists runtime state.
Component catalogs supply discovery hints only; parsers do not discover or
instantiate library components.
