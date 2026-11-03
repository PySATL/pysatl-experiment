# Write your own experiment

An experiment kind is connected to the application through **one provider**.
The provider assembles the kind's configuration, planner, steps, storage, and
permanent cleanup. The framework supplies command dispatch, registration, locking,
execution history, and plan execution.

This tutorial implements `integer_sum`: calculate `1 + 2 + ... + N`, save the
result, and reuse it on subsequent runs with the same input. It uses constant
memory and needs neither generated samples nor reports. It intentionally has its
own configuration structure.

The complete runnable source is
[`integer_sum.py`](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/custom_experiment/integer_sum.py).
A ready-to-use configuration is
[`config.yaml`](https://github.com/PySATL/pysatl-experiment/blob/main/experiment_example/custom_experiment/config.yaml).
Both are in `experiment_example/custom_experiment/` in the checkout. The example
uses only the project's existing dependencies and supports its Python versions.

## Objects you need

| Object in this example | Responsibility | Required for every new kind? |
| --- | --- | --- |
| `IntegerSumExperimentConfig` | Pydantic configuration inheriting `AbstractExperimentConfig` | Yes: supply a typed config for the kind. |
| `IntegerSumConfigParser` | Validate `RawConfig` and translate validation errors | Yes: implement `AbstractConfigParser`. |
| `IntegerSumTask` | Describe one calculation by experiment name and input | Supply suitable task types for your steps; existing types can be reused. |
| `AbstractIntegerSumDAO` | Storage contract consumed by planning and calculation | Needed here to isolate storage; reuse an existing contract when appropriate. |
| `SQLAlchemyIntegerSumDAO` | Read and write results through short sessions | Needed here because this kind introduces persisted results. |
| `RESULTS` | SQLAlchemy table describing owned results | Needed here; a mapped ORM table is also supported. |
| `IntegerSumExperimentPlanner` | Schedule missing work using saved state | Yes: supply an `AbstractExperimentPlanner`. |
| `IntegerSumCalculationStep` | Execute a prepared task | Supply or reuse implementations of `AbstractExperimentStep`. |
| `IntegerSumExperimentProvider` | Assemble all capabilities of the kind | Yes: one provider and one registration. |

`ExperimentComponentsFactory` is reused as the adapter to the execution contract.
There is no new concrete runtime factory, command-registry factory, deletion
factory, or schema manager for this kind.

For readability, the tutorial keeps its classes in one file. In a production
extension, split them by responsibility, preferably one class per file: configs
in `types/configuration`, tasks in `types/planning`, storage contracts and adapters
in `persistence`, planners and steps in `service`, and the provider in `factory`.
Add package docstrings and explicit public re-exports through `__all__`.

## 1. Define configuration and validation

`IntegerSumExperimentConfig` declares the kind identifier, storage connection,
and `upper_bound`. Its upper limit keeps the saved total within the database
integer range. Common metadata comes from `AbstractExperimentConfig`; the base
class does not impose storage or computation settings on other kinds.

The parser accepts already normalized `RawConfig`, calls Pydantic, and converts
`ValidationError` into `ConfigValidationError` with `ConfigIssue` entries. It
neither reads files nor creates services, directories, or database tables.

File loading and path resolution are supplied by `ExperimentConfigService`.
Using the existing `storage_connection` field lets the default `ConfigPathResolver`
resolve relative SQLite paths against the configuration directory. If your
configuration has different path fields or nesting, inject your own
`AbstractConfigPathResolver` through the provider's `path_resolver` argument.

## 2. Define tasks and persistence

`IntegerSumTask` contains only an experiment name and an upper bound. It carries
no DAO, session, or full dataset.

`RESULTS` uses `(experiment_name, upper_bound)` as its primary key. This is also
the reuse identity: changing `N` must schedule a new calculation, while returning
to a saved `N` can reuse its result. For more complex experiments, include every
input and implementation revision that affects whether results can be reused.

The DAO contract separates planning and calculation from SQLAlchemy. The adapter
opens a short session for each read and a transaction for each write. During
inspection, a missing table means there are no saved results. Actual execution
uses strict schema behavior; the provider creates declared tables first.

Every table supplied to the standard deletion DAO must contain an
`experiment_name` column. `owned_tables()` must include **all** data belonging to
the kind, in foreign-key-safe deletion order, including checkpoints and generated
samples when used. Exclude shared catalogs and external archives. The SQLAlchemy
provider adds common history and identity tables automatically.

## 3. Plan and execute separately

The planner reads the saved result. It returns an empty plan when that exact
input is complete; otherwise it returns one `ExperimentPlanItem` whose `step_id`
is `calculate` and whose task is `IntegerSumTask`.

The calculation step checks its task type, calculates `N * (N + 1) // 2`, and
writes the result. It does not choose other steps or their order. The provider's
step mapping uses the same `calculate` identifier as the plan.

This example always reuses completed calculations. It does not declare an
`overwrite` setting. To support overwrite, add an explicit deletion task and
step, and let the planner schedule subsequent work against the expected state
after that deletion. Planning itself must remain read-only.

## 4. Assemble one provider

`IntegerSumExperimentProvider` inherits `SQLAlchemyExperimentProvider` and provides:

- `kind`: the identifier used by configuration and command dispatch;
- `create_config_parser()`: structural validation;
- `storage_connection(config)`: extract this kind's database URL;
- `owned_tables()`: declare schema and deletion ownership;
- `create_draft(name)`: initial configuration for `init`;
- `create_configuration_flow()`: optional interactive dialog (defaults to `None`);
- `assemble(config, sessions, inspection=...)`: bind the planner and deferred steps.

The same assembly path serves inspection and execution. The `inspection` flag is
passed to the DAO so missing tables are accepted only during inspection. The
nested step builder receives `execution_id`; reporting steps can use it to scope
artifacts. This calculation has no report artifacts and does not use that value.

If execution needs additional resources, override the context manager
`open_components()`, acquire them there, and release them in `finally` or with
nested context managers. `open_planner()` must not acquire those resources.
History is opened separately before computation setup; setup and disposal
failures can therefore still be recorded as failed executions.

Here is the complete implementation, included directly from the runnable source:

```python
--8<-- "integer_sum.py"
```

## 5. Register the provider in an application

The final lines of the example create an `ExperimentProviderRegistry`, pass it to
`CLIApplicationFactory(providers=...)`, and create a command tree with
`create_cli(application_factory.create)`. This registry supplies both commands
and permanent deletion; there is no separate registration of cleanup support.
Duplicate kind identifiers are rejected.

The example application registers only `integer_sum`. To expose it alongside the
built-in kinds, use:

```python
from pysatl_experiment.factory import (
    CLIApplicationFactory,
    CriticalValueExperimentProvider,
    ExperimentProviderRegistry,
    PowerExperimentProvider,
    TimeComplexityExperimentProvider,
)

application_factory = CLIApplicationFactory(
    providers=ExperimentProviderRegistry([
        TimeComplexityExperimentProvider(),
        CriticalValueExperimentProvider(),
        PowerExperimentProvider(),
        IntegerSumExperimentProvider(),
    ]),
)
```

This replaces the application's provider list. It does not automatically install
the extension into the standard `experiment` executable. Run your own command
tree, as the example does, or add the provider to
`src/pysatl_experiment/factory/provider/default_experiment_providers.py` when
contributing a kind to this repository. Register the kind once; do not modify the
CLI's command implementations.

The default built-in registry injects a shared deletion handler that removes
stray records for the same globally unique name across built-in result tables.
A custom provider list uses each provider's declared ownership. If several kinds
need cleanup across a union of tables, compose one
`SQLAlchemyExperimentDeletionDAO` in deletion order and pass it through their
`deletion_handler` constructor argument. Individual providers must still declare
all data their kind owns.

## 6. Run the example

From the repository root, install dependencies and create a disposable directory:

```bash
poetry install
mkdir -p /tmp/pysatl-integer-sum
```

Initialize a configuration through the example CLI. Keep this command prefix for
all subsequent operations; the stock CLI does not register `integer_sum`.

```bash
poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite \
  init /tmp/pysatl-integer-sum/demo.yaml --type integer_sum
```

The generated document contains:

```yaml
experiment_name: demo
experiment_type: integer_sum
storage_connection: sqlite:///results.sqlite
upper_bound: 10
```

Alternatively, copy the supplied `config.yaml` into the disposable directory. Its
experiment name is `integer_sum_demo`; use that name in management commands.
Relative storage resolves to `/tmp/pysatl-integer-sum/results.sqlite` regardless
of the working directory used to launch the CLI.

Validate, inspect the plan, and execute:

```bash
poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite \
  validate /tmp/pysatl-integer-sum/demo.yaml

poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite \
  plan /tmp/pysatl-integer-sum/demo.yaml --json

poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite \
  run /tmp/pysatl-integer-sum/demo.yaml --json
```

Initialization, validation, and plan inspection do not create the result database
or register an execution. The first plan includes `calculate`. Execution saves
`55` in `example_integer_sum_result` and records a succeeded execution. The CLI
reports an execution identifier and no report paths because this kind does not
build reports.

Run `plan` again: there is no work. Run `run` again: the saved result is reused,
and a new succeeded history entry is still recorded. Change `upper_bound` to
`20`: planning schedules a calculation for the new input, whose result is `210`.

Read the saved results using SQLAlchemy:

```bash
poetry run python - <<'PY'
from sqlalchemy import create_engine, text

engine = create_engine("sqlite:////tmp/pysatl-integer-sum/results.sqlite")
try:
    with engine.connect() as connection:
        for row in connection.execute(text(
            "SELECT experiment_name, upper_bound, total "
            "FROM example_integer_sum_result ORDER BY upper_bound"
        )):
            print(tuple(row))
finally:
    engine.dispose()
PY
```

Inspect history, then remove the disposable experiment:

```bash
poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite runs list demo

poetry run python experiment_example/custom_experiment/integer_sum.py \
  --registry /tmp/pysatl-integer-sum/registry.sqlite delete demo
```

Deletion asks for confirmation. It removes owned result rows, execution history,
identity, the configuration file, and registration. Other experiments, the
result database file, shared catalogs, and report files are retained. The sample
configuration shipped in the repository is untouched when using the disposable
copy created above.

## Extending the example

For generated observations, reuse `Sample`, generator factories, batch readers,
processors, and writers. Keep large computations bounded in memory; do not put
full datasets into tasks or plans. Add report steps as separate plan assignments;
multiple templates are supported, and report construction is sequential.

For another database backend, reuse the DAO contract and replace its adapter.
For a backend outside SQLAlchemy, implement `AbstractExperimentProvider` with
appropriate command, resource, and deletion adapters. These changes do not
require branches in generic command dispatch or execution.

## Verify an extension

The executable tutorial is covered by
`tests/integration/test_custom_experiment_example.py`:

```bash
poetry run pytest -q tests/integration/test_custom_experiment_example.py
```

It launches the example CLI from another working directory, checks that inspection
creates no database, verifies the saved totals and reuse behavior, reads execution
history, and confirms permanent cleanup. Invalid limits are rejected before any
storage is created. For your own kind, also unit-test the planner and calculation
step against a fake DAO, keeping those tests independent of a real database.


## Report internal progress

The SQLAlchemy provider base receives an execution observer from the application.
Pass `self._progress` into steps and services that support it. Components depend
on `AbstractProgressObserver`, with `NullProgressObserver` as their standalone
default. They do not import Rich or send the observer to worker processes.

For a calculation, the internal pattern is:

```python
with self._progress.open("Calculation", total=expected_count, unit="samples") as scope:
    for result in receive_worker_results():
        scope.advance()
        buffer.add(result)
    scope.phase("Saving remaining results")
    buffer.flush()
```

The writer calls `scope.persisted(represented_count)` after a successful commit,
including for full batches written during the loop. An aggregate can represent
many samples despite occupying one database row. An in-memory writer must not
claim persistence. Use `BatchProgressObserver(scope)` with the reusable batch
runner for per-input completion notifications.

For unknown-duration library work, use `scope.phase("Resolving calibration")`
with an unknown total. Do not invent completion percentages. See
[scoped execution progress](architecture.md#scoped-execution-progress) for the
shared observer lifecycle, thread safety, and presentation configuration.


## Add an interactive configuration dialog

Implement `AbstractConfigurationFlow` from `pysatl_experiment.cli.interactive`.
Its `sections` property returns an ordered mapping of section identifiers to
labels. Its `edit(section, draft, ui, catalog)` method edits the supplied
`ConfigurationDraft` using `AbstractWizardUI` prompts. The wizard presents these
sections, revisits them on request, and handles preview, final validation, and
saving. The draft stores unvalidated source values; the flow must not create a
second validated configuration model or resolve file paths itself.

Override `create_configuration_flow()` on the same experiment provider to return
your flow. No additional provider registration or branch in the CLI is needed.
The flow can use an arbitrary section structure; the built-in scenario dialogs
are reusable helpers, not a requirement for new experiment kinds.

A minimal provider hook looks like this (using your concrete flow):

```python
@override
def create_configuration_flow(self) -> AbstractConfigurationFlow:
    return MyConfigurationFlow()
```

Import contracts from their concrete modules for internal dependencies. Keep
imports of a concrete dialog inside the provider hook if needed to avoid loading
terminal presentation while importing the provider. A provider without a dialog
continues to support noninteractive `init CONFIG --type KIND`.

For UI-independent tests, inject `wizard_ui` and `catalog` into
`CLIApplicationFactory`. Tests can supply an `AbstractWizardUI` implementation
with scripted answers; no terminal, database, or experiment runtime is needed.
