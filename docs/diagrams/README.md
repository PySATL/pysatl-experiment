# Implementation diagrams

These diagrams describe the current `src/pysatl_experiment` implementation.
They show selected responsibilities rather than every class or method.

| Diagram | Scope | Implementation to consult when updating |
| --- | --- | --- |
| [Framework components](experiment_architecture.svg) | Provider registration, configuration, execution and persistence contracts | `factory/provider/`, `service/configuration/`, `service/execution/` |
| [Execution lifecycle](execution_lifecycle.svg) | Name reservation, independent history scope, runtime and failure recording | `service/execution/configured_experiment_runner.py`, `factory/provider/sql_alchemy_experiment_provider.py` |
| [Storage schema](database_schema.svg) | Registry and experiment tables; selected logical references | `persistence/sqlalchemy/models/` |
| [Time complexity](time_complexity_flow.svg) | Optional deletion, missing generation, isolated timing and reports | `service/planning/time_complexity_experiment_planner.py` |
| [Critical values](critical_value_flow.svg) | Generated null samples, library calculations and saved references | `service/planning/critical_value_experiment_planner.py`, `service/critical_value/` |
| [Power](power_flow.svg) | Frozen calibration and saved rejection counts | `service/planning/power_experiment_planner.py`, `service/power/` |
| [Efficiency](efficiency_flow.svg) | Secondary analysis of a successful power execution | `service/planning/efficiency_experiment_planner.py`, `service/efficiency/` |

## Editing and regeneration

The editable source is [render_diagrams.py](render_diagrams.py). It uses the
project's existing Matplotlib dependency; no diagram service or extra package is
required. With project dependencies installed, run from the repository root:

```bash
poetry run python docs/diagrams/render_diagrams.py
```

The command writes matching SVG and PNG files beside the source. SVG keeps text
as text, and PNG is exported at 160 dpi. Update the source and regenerate both
formats instead of editing exported files separately. The script reads table
names, column names, types, nullability and primary keys from ORM metadata; it
does not connect to a database. Layout and explanatory links are maintained by
hand and should be reviewed when models change.

In the schema, a dashed arrow is a **logical reference**, not an SQL foreign key.
The current models declare no SQL foreign keys between these tables. The user
registry and experiment database have separate lifecycles and can be separate
files. The external `pysatl-criterion` catalog is shown as a boundary, without
inventing tables for a library-owned schema. The drawing omits SQL indexes,
check constraints and the separate SQLite files used for lock coordination.

Overwrite preserves execution history, identity and registration. Permanent
deletion removes owned rows and the registration, while keeping reports, the
database file and the shared library catalog. The obsolete schema drawings are
available in Git history.
