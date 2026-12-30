"""Build the EN design document (.docx), mirror of the RU version (condensed)."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor


HERE = Path(__file__).parent
DIAG = HERE / "diagrams"
OUT = HERE / "PySATL-experiment_Design_Document_EN.docx"

doc = Document()
doc.styles["Normal"].font.name = "Calibri"
doc.styles["Normal"].font.size = Pt(11)


def h(text, level=1):
    doc.add_heading(text, level=level)


def p(text, bold=False):
    par = doc.add_paragraph()
    par.add_run(text).bold = bold
    return par


def bullets(items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def table(headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for i, htxt in enumerate(headers):
        t.rows[0].cells[i].text = htxt
        for par in t.rows[0].cells[i].paragraphs:
            for run in par.runs:
                run.bold = True
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = str(val)
    doc.add_paragraph()


def figure(filename, caption, width=16.5):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.add_run().add_picture(str(DIAG / filename), width=Cm(width))
    cap = doc.add_paragraph(caption)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in cap.runs:
        run.italic = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x52, 0x67, 0x80)


doc.add_heading("PySATL Experiment", level=0)
doc.add_heading("Formal Design Document — Current Architecture", level=2)
p("Version 2.1 — 30 December 2026. Code baseline: main @ 2ed1762, release line v1.0.0.", bold=True)
p(
    "This document supersedes the v1.0 design document (August 2026), which described the previous implementation. "
    "That implementation and its tests were removed from the working tree and remain available in Git history; "
    "legacy materials are preserved in design-docs/legacy/. Legacy configurations are not supported; no automatic "
    "compatibility or conversion is provided."
)
p(
    "Sources: AGENTS.md (project rules), docs/architecture.md, docs/cli.md, src/pysatl_experiment and CHANGELOG.md. "
    "The RU edition is the primary, more detailed version."
)
doc.add_page_break()

h("1. Purpose and goals")
p(
    "pysatl-experiment is an extensible OOP framework for statistical experiments on goodness-of-fit criteria. "
    "Five experiment kinds are provided:"
)
bullets(
    [
        "time_complexity — performance measurement of statistic evaluation;",
        "critical_value — critical bounds via the external pysatl-criterion library;",
        "power — test power on stored samples and frozen calibrations;",
        "efficiency — Hodges–Lehmann analysis of saved power results or direct Bahadur estimation, with an analytic KL exponent;",
        "generation_only — labelled samples with fixed or randomly drawn distribution parameters.",
    ]
)
p(
    "Architectural goals: extensibility (new kinds, steps, databases, configuration formats, report templates), "
    "reproducibility (seeded generation, configuration snapshots, execution history), bounded memory (paged processing), "
    "fault tolerance (reuse/overwrite, durable history), and separation of concerns (construction vs. use, "
    "planning vs. execution, business logic vs. storage)."
)

h("2. Actors and use cases")
table(
    ["ID", "Actor", "Scenario"],
    [
        ["UC-1", "Researcher", "Create and validate a starter config: experiment init / validate"],
        ["UC-2", "Researcher", "Interactive configuration wizard: experiment config"],
        ["UC-3", "Researcher", "Read-only plan inspection: experiment plan"],
        ["UC-4", "Researcher", "Run any of the five kinds: experiment run CONFIG"],
        ["UC-5", "Researcher", "Register an existing config without running; list / show"],
        ["UC-6", "Researcher", "Permanently delete an experiment: delete NAME (confirmed)"],
        ["UC-7", "Researcher", "Rerun with reuse (missing checkpoints only) or overwrite (scoped cleanup first)"],
        ["UC-8", "Researcher", "Inspect execution history: runs (statuses, report paths, tracebacks)"],
        ["UC-9", "Researcher", "Criterion introspection: catalog"],
        ["UC-10", "DevOps", "Docker execution with persistent user_data"],
        ["UC-11", "Integrator", "Programmatic use and registration of custom experiment kinds"],
    ],
)

h("3. Requirements")
table(
    ["ID", "Requirement", "Verification"],
    [
        [
            "FR-1",
            "Full CLI (init, validate, plan, run, register, list, show, delete, config, runs, catalog); validation before execution",
            "tests/cli",
        ],
        [
            "FR-2",
            "Five kinds registered via providers; no per-kind branches in the generic lifecycle",
            "tests/factory, tests/service",
        ],
        [
            "FR-3",
            "Reuse executes only missing checkpoints; overwrite plans against the expected empty state",
            "tests/service/planning",
        ],
        [
            "FR-4",
            "Paged reader→processor→writer processing; configuration-controlled parallelism",
            "tests/service/batch, tests/parallel",
        ],
        [
            "FR-5",
            "History: running committed before runtime setup; succeeded/failed with traceback; crash leaves running",
            "tests/persistence, tests/service/execution",
        ],
        ["FR-6", "Deletion preserves the shared criterion catalog, reports and the DB file", "tests/service/deletion"],
        ["FR-7", "HTML/PDF reports; multiple templates per experiment", "tests/service/reporting"],
        [
            "FR-8",
            "Efficiency: numeric HL estimate plus analytic KL exponent for the normal location-scale family",
            "test_analytic_exponent.py, test_efficiency_calculation_step.py",
        ],
    ],
)
bullets(
    [
        "NFR-1 Reproducibility: validated config snapshot with resolved paths stored per execution.",
        "NFR-2 Bounded memory: plans carry range metadata, not observations; samples are paged.",
        "NFR-3 Fault tolerance: independent history transactions; no execution when history storage is unavailable.",
        "NFR-4 Concurrency: per-name experiment lock (SQLAlchemyExperimentLock) for runs and deletion.",
        "NFR-5 Extensibility: one provider per kind; pluggable storage, formats and templates.",
        "NFR-6 Observability: JSON/Rich logging and scoped progress observers.",
        "NFR-7 Typing: mandatory annotations; the Sample type for observation samples; Pydantic models as internal configs.",
    ]
)

h("4. System context (C1)")
figure(
    "c1_context.png",
    "Fig. 1. Context: actors, external pysatl-criterion, result DB, user registry, file system. (Labels in RU.)",
)
p(
    "System boundary: pysatl-criterion (PyPI, >=2.0.0,<3.0.0) is external and owns criteria, the source catalog, quantiles and "
    "immutable calculation archives. The framework owns samples, measurements, calibrations, power aggregates, "
    "efficiency results, references to library calculations and execution history."
)

h("5. Containers and components (C2)")
figure("c2_components.png", "Fig. 2. Subsystems of src/pysatl_experiment. (Labels in RU.)")
table(
    ["Subsystem", "Responsibility"],
    [
        [
            "cli",
            "Thin Click adapters; create_cli with an injectable composition root; interactive wizard; output and progress",
        ],
        [
            "configuration + service/configuration",
            "JSON/YAML loading (extensible), RawConfig, path resolution, per-kind Pydantic parsers, document writers",
        ],
        [
            "factory, factory/provider",
            "CLIApplicationFactory, ExperimentProviderRegistry, AbstractExperimentProvider, SQLAlchemyExperimentProvider[ConfigT], five kind providers",
        ],
        ["service/planning", "Per-kind planners, CheckpointRangePlanner, ExperimentPlanBuilder; read-only DB access"],
        ["service/execution", "ConfiguredExperimentRunner, plan executor, AbstractExperimentStep implementations"],
        [
            "service/* (generation, measurement, critical_value, power, efficiency, deletion)",
            "Domain logic of steps and calculations",
        ],
        ["service/reporting", "JinjaReportPublisher, PDF conversion, ReportArtifactPathResolver"],
        ["persistence", "DAO contracts, SQLAlchemy implementations, ORM models, queries; registry and locks"],
        ["types", "Pydantic configs, Sample, Task/Spec/Key/Query/Context, StepStatus"],
        ["parallel, loggers, system, utils", "ProcessPoolExecutor, batch infrastructure, logging, GC, utilities"],
        ["resources", "Report templates and starter configs bundled once inside the package"],
    ],
)

h("5.1. C3 — execution components")
figure("c3_execution.png", "Fig. 3. Runner, planners, executors, steps and domain services. (Labels in RU.)")
h("5.2. C3 — configuration and persistence")
figure("c3_configuration.png", "Fig. 4. Configuration chain and storage boundaries. (Labels in RU.)")
h("5.3. C4 — code level")
figure("c4_providers_steps.png", "Fig. 5. Provider and step hierarchies (dashed = inheritance). (Labels in RU.)")
figure("c4_configuration_types.png", "Fig. 6. Configs, Sample, result types and ORM/DAO. (Labels in RU.)")

h("6. Run lifecycle")
figure("run_lifecycle.png", "Fig. 7. experiment run CONFIG sequence. (Labels in RU.)")
bullets(
    [
        "Every accepted run with a valid configuration receives an execution_id before runtime components are created.",
        "An experiment_execution row with status running is committed in its own transaction (name, kind, path, config snapshot, start).",
        "The runtime factory exposes open_history(config) separately from open(config), so history survives component setup failures.",
        "Planning is read-only; under overwrite, subsequent tasks are planned against the expected empty state.",
        "The executor binds plan tasks to provider steps; step order belongs to the kind's plan, not the generic engine.",
        "Reports run sequentially; artifacts are named NAME-REPORT_ID.html/.pdf with a deterministic SHA-256-based REPORT_ID.",
        "Completion records succeeded, or failed with a traceback; a killed process leaves running until explicit "
        "experiment runs recover NAME verifies its registration and lock scope.",
    ]
)

h("7. Configuration chain")
bullets(
    [
        "ConfigLoader returns LoadedConfig (RawConfig + absolute source_path); file format is decoupled from validation.",
        "ConfigPathResolver resolves user paths relative to the configuration file directory, including relative SQLite URLs; server URLs are untouched.",
        "AbstractConfigParser.parse(raw) yields a validated *ExperimentConfig; parsers never read files or query criterion registries.",
        "The Pydantic model is the internal config itself; shared fields live in AbstractExperimentConfig, shared settings in ConfigModel.",
        "Loading and validation create no directories, databases or reports. Export uses ConfigDocumentWriter with replaceable serializers.",
        "The interactive wizard edits a ConfigurationDraft and reuses the same loader/resolver/parser.",
    ]
)

h("8. Providers and the kind registry")
p(
    "A new kind is connected by a single provider via ExperimentProviderRegistry. SQLAlchemyExperimentProvider[ConfigT] "
    "reuses resource scopes, inspection, execution and deletion; no per-kind runtime/command/deletion factories."
)
table(
    ["Provider member", "Purpose"],
    [
        ["kind", "Kind identifier; duplicates are rejected"],
        ["create_config_parser()", "Kind-specific configuration parser"],
        [
            "storage_connection / owned_tables",
            "DB selection and the complete owned-table list in FK-safe deletion order",
        ],
        ["assemble(...)", "Planner binding and deferred step construction; inspection=True for read-only"],
        ["open_components()", "Extra execution resources (e.g. the criterion catalog)"],
        ["create_draft() / create_configuration_flow()", "Optional starter document and interactive dialog"],
    ],
)

h("9. Planning, steps and data processing")
bullets(
    [
        "Planners read persisted state through persistence abstractions and produce ordered task plans (extensible with dependencies).",
        "A plan item pairs a step with a task containing range metadata; observations are never loaded into plans.",
        "Steps extend AbstractExperimentStep; deletion steps receive an explicit cleanup scope.",
        "Large data is processed as reader → optional processor → writer with batched writes; independent tasks may run in parallel workers.",
        "Reports are sequential, read stored results only, and never substitute current catalog rows for archived data.",
    ]
)

h("10. Experiment kinds")
h("10.1. Time complexity", 2)
p(
    "Scenarios bind a generation distribution to its own criterion set. The planner finds missing sample and measurement "
    "ranges; measurements are isolated and the timing environment is recorded (--environment-id or a stable host description). "
    "Reuse preserves samples and measurements; overwrite deletes experiment data via TimeComplexityDeletionFacade, "
    "keeping the configuration and registration."
)
h("10.2. Critical value", 2)
p(
    "Null samples are generated; statistics are evaluated in bounded batches and passed to the native library service "
    "(PreparedStatisticDistributionResolver) without another Monte Carlo run. The library owns sources, quantiles and "
    "archives; the experiment stores only critical_value_reference rows. execute.catalog_max_statistics bounds the "
    "library's whole-array operation. Overwrite and deletion preserve the shared catalog and archives."
)
h("10.3. Power", 2)
p(
    "PowerCalibrationService restores frozen experiment-owned bounds first; new calibrations reuse the catalog or run "
    "Monte Carlo with persisted sources and cached bounds. power_calibration stores frozen bounds, level, criterion "
    "identity and simulation count; power_result stores binomial counts. Intermediate statistics are not persisted; "
    "interrupted aggregates are recomputed from retained samples. An undersized/oversized calibration is an error."
)
h("10.4. Efficiency", 2)
p(
    "Efficiency supports secondary Hodges–Lehmann analysis of the latest successful power execution and direct Bahadur "
    "estimation from independently generated null statistics. The calculation steps:"
)
bullets(
    [
        "read only exact result_id and calibration_id bindings stored in power_execution_result, including reused "
        "aggregates; the source execution is checked before and after reading each curve;",
        "fit Hodges–Lehmann numerically; EfficiencyEstimate carries rho, standard_error, confidence_interval, points and analytic;",
        "use quantile thresholds, streaming TailCountAccumulator batches, persisted efficiency_p_value counts and BIC "
        "model selection for Bahadur estimation; no prior power run is required;",
        "chain AbstractAnalyticExponent providers: NormalLocationScaleExponent computes KL(F_alternative || F_hypothesis) "
        "for normal location-scale pairs; other families yield analytic = None.",
    ]
)
p("The efficiency report distinguishes finite-sample rho, the analytic limit value and the numerical Bahadur estimate.")
h("10.5. Generation only", 2)
p(
    "GenerationOnlyExperimentProvider stores observations, effective distribution parameters and per-sample seeds in "
    "generated_sample. Fixed parameters and independent uniform parameter streams are supported. Criteria and reports "
    "do not run. Public run_generation and iter_labelled_samples use a read-only service without registration, history "
    "or schema creation."
)

h("11. Persistence")
figure("database_schema.png", "Fig. 8. Database schema (diagram copied from docs/diagrams).", width=15.5)
bullets(
    [
        "All access goes through DAO contracts and SQLAlchemy; no direct sqlite3 adapters.",
        "Observation samples use the immutable Sample type (types/sample.py) with dimension/finiteness checks; raw arrays "
        "appear only at library and serialization boundaries.",
        "experiment_execution stores name, kind, execution_id, config path and snapshot, UTC timestamps, status, report "
        "paths and tracebacks.",
        "The user registry (~/.pysatl-experiment/registry.sqlite, overridable via --registry or PYSATL_EXPERIMENT_REGISTRY) "
        "maps globally unique names to kind, config and DB; the kind never changes on overwrite.",
        "SQLAlchemyExperimentLock uses a dedicated SQLite exclusive transaction per experiment name with NullPool; "
        "process termination releases the lease.",
        "History is preserved across reuse/overwrite and removed only by a full delete NAME.",
    ]
)

h("12. Reports")
bullets(
    [
        "JinjaReportPublisher: strict template loading, streamed HTML rendering, temporary-file cleanup, HTML/PDF publication.",
        "Exactly one of template / template_path per report; multiple reports per experiment.",
        "output_format: pdf keeps only the final PDF.",
        "Artifacts live in each report's results_path; previous runs' files are never overwritten.",
        "Memory: aggregate tuples for repeated template passes; charts keep curve data, not observation arrays.",
    ]
)

h("13. Parallelism, progress, logging")
bullets(
    [
        "ProcessPoolExecutor for independent tasks; observers never cross into worker processes.",
        "AbstractProgressObserver.open returns a scoped AbstractProgressScope (advance/persisted/phase); "
        "RichProgressObserver renders to stderr; NullProgressObserver is the default.",
        "Measurement notifications and rendering stay outside timed statistic calls.",
        "Logging: JSON formatter and Rich console, configured via --log-level/--log-file.",
    ]
)

h("14. CLI and Docker")
table(
    ["Command", "Purpose"],
    [
        ["experiment init CONFIG --type KIND", "Starter config from packaged resources"],
        ["experiment config", "Interactive configuration wizard"],
        ["experiment validate CONFIG", "Validation without side effects"],
        ["experiment plan CONFIG", "Read-only plan inspection (no schema or history writes)"],
        ["experiment run CONFIG", "Full lifecycle (section 6)"],
        ["experiment register CONFIG", "Register an existing config without running"],
        ["experiment list / show NAME", "Registry listing and details"],
        ["experiment delete NAME", "Confirmed permanent deletion"],
        ["experiment runs list / show / recover", "Execution history and explicit interrupted-run recovery"],
        ["experiment catalog", "pysatl-criterion introspection"],
    ],
)
p(
    "Equivalent entry point: python -m pysatl_experiment run CONFIG. Docker defaults to the same experiment CLI "
    "with the same configuration chain; the mounted working directory's relative layout is preserved."
)

h("15. Extensibility")
bullets(
    [
        "New kind: one SQLAlchemyExperimentProvider[YourConfig] (or AbstractExperimentProvider for other backends), registered once.",
        "New steps and combinations: the kind's planner defines composition and order; the executor stays generic.",
        "New databases: DAO contracts plus implementations; server URLs are supported.",
        "New configuration formats: ConfigLoader readers and ConfigDocumentWriter serializers in CLIApplicationFactory.",
        "New templates: Jinja templates via package resources; report components receive execution_id for artifact scoping.",
        "Known limitation: heavily fragmented checkpoints can produce large in-memory plans.",
    ]
)

h("16. Architecture-to-code mapping")
table(
    ["Subsystem", "Path"],
    [
        ["CLI and wizard", "src/pysatl_experiment/cli/, cli/interactive/"],
        ["Configuration", "configuration/, service/configuration/, types/configuration/"],
        ["Providers and factories", "factory/, factory/provider/"],
        ["Planning and execution", "service/planning/, service/execution/"],
        ["Kinds", "service/{measurement,critical_value,power,efficiency,generation}/ and matching types/"],
        ["Reporting", "service/reporting/, resources/"],
        ["Persistence", "persistence/ (db_store, models, queries, sqlalchemy)"],
        ["Registry and locks", "persistence/sqlalchemy/"],
        ["Samples", "types/sample.py"],
        ["Progress and logging", "service/progress/, loggers/"],
        ["Tests", "tests/ (pytest + CI)"],
    ],
)

h("17. Differences from the legacy architecture")
table(
    ["Aspect", "Legacy (v1.0)", "Current"],
    [
        [
            "CLI",
            "create / configure / show / build-and-run",
            "run CONFIG + init/validate/plan/register/list/show/delete/config/runs/catalog",
        ],
        [
            "Configuration",
            "JSON in user_data/.experiments, CLI flags",
            "JSON/YAML file → RawConfig → path resolver → per-kind Pydantic parser",
        ],
        [
            "Kinds",
            "critical_value, power, time_complexity",
            "time_complexity, critical_value, power, efficiency, generation_only",
        ],
        ["Kind registration", "Per-kind factories", "Single provider via ExperimentProviderRegistry"],
        ["Execution", "Fixed pipeline, scheduler", "Per-kind planner + generic executor, reader→processor→writer"],
        ["Identity", "Experiment name", "Name + user registry + locks + execution_id history"],
        ["Samples", "list[float]/NDArray", "Immutable Sample type"],
        ["Deletion", "Storage cleanup", "ExperimentDeletionFacade: data → config → registration; catalog preserved"],
        ["Diagrams", "PySATL Experiment final v2.drawio", "design-docs/current/diagrams/ + docs/diagrams/"],
    ],
)

h("18. Test cases (summary)")
p(
    "The RU edition (section 18) contains the full step-by-step cases with preconditions and expected results. "
    "The table below mirrors their coverage and automated-test mapping."
)
table(
    ["ID", "Scope", "Expected result (summary)", "Automated test"],
    [
        [
            "TC-01",
            "init starter config",
            "Exclusive creation from packaged resources",
            "tests/integration/test_configuration_examples.py",
        ],
        ["TC-02", "validate invalid config", "Pydantic error; no side effects", "tests/configuration/test_parser.py"],
        [
            "TC-03",
            "relative paths from another cwd",
            "Resolved against the config directory",
            "tests/configuration/test_factory.py",
        ],
        ["TC-04", "plan on a missing DB", "Read-only; no DB/history/reservation", "tests/cli/test_run.py"],
        [
            "TC-05",
            "custom config format",
            "CLI and wizard reuse the new reader",
            "tests/cli/test_configuration_extensions.py",
        ],
        ["TC-06", "register / list / show", "Name↔kind↔config↔DB without execution", "tests/cli/test_management.py"],
        ["TC-07", "run with a name of another kind", "Rejected; kind is immutable", "tests/cli/test_run.py"],
        [
            "TC-08",
            "concurrent run and delete",
            "Second operation blocked; lease released on exit",
            "tests/persistence/test_experiment_lock.py",
        ],
        [
            "TC-09",
            "confirmed delete",
            "Data+config+registration removed; catalog, reports, DB file kept; name reusable",
            "tests/cli/test_delete.py",
        ],
        ["TC-10", "delete failure midway", "Registration kept for retry; new runs blocked", "tests/cli/test_delete.py"],
        [
            "TC-11",
            "successful run",
            "running before runtime; succeeded with report paths",
            "tests/service/execution/test_execution_history.py",
        ],
        [
            "TC-12",
            "step failure",
            "failed + traceback; same execution_id in the exception",
            "test_execution_history.py",
        ],
        ["TC-13", "killed process", "running record preserved; new attempt gets a new id", "test_execution_history.py"],
        ["TC-14", "history DB unavailable", "Execution never starts", "test_execution_history.py"],
        [
            "TC-15",
            "reuse/overwrite history",
            "All attempts retained; stable pagination; delete purges",
            "tests/cli/test_management.py",
        ],
        [
            "TC-16",
            "reuse after interruption",
            "Only missing ranges replanned",
            "tests/service/planning/test_missing_range_planner.py",
        ],
        [
            "TC-17",
            "overwrite with stale results",
            "Deletion first; nothing skipped due to doomed results",
            "tests/service/planning/test_plan_snapshots.py",
        ],
        ["TC-18", "large data, batched", "reader→processor→writer; bounded memory", "tests/service/batch"],
        [
            "TC-19",
            "scenario mapping, default hypothesis",
            "No cartesian product; environment recorded",
            "test_time_complexity_experiment_planner.py",
        ],
        ["TC-20", "time-complexity overwrite", "Data deleted; config and registration kept", "tests/cli/test_run.py"],
        [
            "TC-21",
            "critical value run + report",
            "Library owns calculation; report reads the immutable archive",
            "test_critical_value_integration.py",
        ],
        [
            "TC-22",
            "CV overwrite/delete",
            "Catalog and archives preserved; catalog_max_statistics enforced",
            "tests/service/critical_value",
        ],
        [
            "TC-23",
            "power rerun",
            "Frozen bounds restored; aggregates reused; no statistic table",
            "test_power_integration.py",
        ],
        [
            "TC-24",
            "bad calibration / interrupted aggregate",
            "Size mismatch is an error; aggregate recomputed from samples",
            "tests/service/power/test_power.py",
        ],
        ["TC-25", "numeric HL fit", "rho, standard error, CI, exact points", "test_hodges_lehmann_estimator.py"],
        [
            "TC-26",
            "analytic exponent formula",
            "0; d²/2σ²; 0.5(v−1−ln v); unsupported → None",
            "test_analytic_exponent.py",
        ],
        [
            "TC-27",
            "step attaches analytic; legacy rows",
            "Attached when supported; old rows read as None without migration",
            "test_efficiency_calculation_step.py",
        ],
        [
            "TC-28",
            "efficiency CLI run",
            "Hypothesis/distribution from the power snapshot; limit-value note in report",
            "tests/cli/test_efficiency.py",
        ],
        ["TC-29", "report artifacts", "No overwriting across runs; PDF-only mode", "test_persisted_reports.py"],
        [
            "TC-30",
            "examples, custom kind, PostgreSQL",
            "Examples run; one-provider extension; server DB lifecycle",
            "tests/integration",
        ],
    ],
)

# ---------------- 19 ----------------
h("19. Appendix: artifacts")
bullets(
    [
        "Diagrams in one file: design-docs/current/diagrams/PySATL-experiment_architecture.drawio — C1/C2, lifecycle, "
        "C3/C4, complete c4_all_classes and per-package c4_classes_* sheets; experiment_architecture and "
        "database_schema are embedded as SVG images from docs/diagrams.",
        "Auditable class list: design-docs/current/diagrams/class_inventory.md. generate_diagrams.py and "
        "class_diagrams.py rebuild it from every module's AST, including nested classes.",
        "Repository diagrams: experiment_architecture.(png|svg), database_schema.(png|svg) copied from docs/diagrams (main @ 2ed1762).",
        "User documentation: docs/architecture.md, docs/cli.md, docs/configuration.md, docs/criterion_caching.md, docs/custom_experiment.md.",
        "Legacy materials: design-docs/legacy/ (v1.0 RU/EN documents, old drawio files, the 17.10.2026 actuality report).",
        "Release line: main @ 2ed1762 and CHANGELOG.md for v1.0.0.",
    ]
)

doc.save(OUT)
print("saved:", OUT)
