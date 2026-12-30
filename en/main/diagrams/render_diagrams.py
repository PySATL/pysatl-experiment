"""Render implementation diagrams using the project's Matplotlib dependency.

Run ``poetry run python docs/diagrams/render_diagrams.py`` from the repository.
Coordinates are in inches, measured from the top left. SVG retains text and
PNG is exported at 160 dpi. Table columns come from ORM metadata, without
opening a database. Other diagrams intentionally show selected responsibilities.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib


matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

from pysatl_experiment.persistence.sqlalchemy.models import ORMBase


OUTPUT = Path(__file__).resolve().parent
INK = "#243746"
ACCENT = "#205c80"
PALE = "#edf3f7"


class Diagram:
    """Draw fixed-layout boxes and directed, explicitly routed connections."""

    def __init__(self, title: str, subtitle: str, width: float, height: float) -> None:
        self.figure, self.axes = plt.subplots(figsize=(width, height))
        self.figure.subplots_adjust(left=0, right=1, bottom=0, top=1)
        self.axes.set(xlim=(0, width), ylim=(height, 0))
        self.axes.axis("off")
        self.axes.text(0.4, 0.45, title, fontsize=19, weight="bold", color=INK, va="center")
        self.axes.text(0.4, 0.88, subtitle, fontsize=10, color=INK, va="center")
        self.boxes: dict[str, tuple[float, float, float, float]] = {}

    def box(self, key: str, x: float, y: float, width: float, height: float, title: str, body: str) -> None:
        """Place a responsibility or table with a separate heading band."""
        self.boxes[key] = x, y, width, height
        self.axes.add_patch(Rectangle((x, y), width, height, facecolor="white", edgecolor=INK, linewidth=0.9))
        self.axes.add_patch(Rectangle((x, y), width, 0.42, facecolor=PALE, edgecolor=INK, linewidth=0.9))
        self.axes.text(x + 0.12, y + 0.21, title, fontsize=10, weight="bold", color=INK, va="center")
        self.axes.text(x + 0.12, y + 0.57, body, fontsize=9, color=INK, va="top", linespacing=1.5)

    def arrow(
        self,
        start: str,
        end: str,
        label: str = "",
        *,
        horizontal: bool = False,
        dashed: bool = False,
    ) -> None:
        """Connect aligned box edges; dashed links denote logical associations."""
        x, y, w, h = self.boxes[start]
        ex, ey, ew, eh = self.boxes[end]
        if horizontal:
            forward = ex > x
            a = (x + w if forward else x, y + h / 2)
            b = (ex if forward else ex + ew, ey + eh / 2)
        else:
            forward = ey > y
            a = (x + w / 2, y + h if forward else y)
            b = (ex + ew / 2, ey if forward else ey + eh)
        self.axes.add_patch(
            FancyArrowPatch(
                a,
                b,
                arrowstyle="-|>",
                mutation_scale=12,
                linewidth=1.1,
                color=ACCENT,
                linestyle="--" if dashed else "-",
                shrinkA=3,
                shrinkB=3,
            )
        )
        if label:
            self.axes.text(
                (a[0] + b[0]) / 2 + (0 if horizontal else 0.1),
                (a[1] + b[1]) / 2 - (0.12 if horizontal else 0),
                label,
                fontsize=8,
                color=ACCENT,
                ha="center" if horizontal else "left",
                va="center",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
            )

    def note(self, x: float, y: float, text: str) -> None:
        """Add a caption outside the connected boxes."""
        self.axes.text(x, y, text, fontsize=10, color=INK, va="top", linespacing=1.5)

    def save(self, name: str) -> None:
        """Export stable vector and raster versions with matching content."""
        for extension in ("svg", "png"):
            metadata = {"Date": None} if extension == "svg" else {"Software": "Matplotlib"}
            path = OUTPUT / f"{name}.{extension}"
            self.figure.savefig(path, dpi=160, metadata=metadata, facecolor="white")
            if extension == "svg":
                path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
        plt.close(self.figure)


def architecture() -> None:
    """Show composition separately from the configuration and execution paths."""
    d = Diagram("Framework components", "Selected contracts and implementations in src/pysatl_experiment", 14, 9)
    d.box(
        "registry",
        0.4,
        1.4,
        4,
        1.5,
        "ExperimentProviderRegistry",
        "Selects a provider by experiment kind.\nNew kinds register their own provider.",
    )
    d.box(
        "provider",
        4.95,
        1.4,
        4.1,
        1.5,
        "AbstractExperimentProvider",
        "SQLAlchemyExperimentProvider reuses\nconfiguration, resource scopes and deletion.",
    )
    d.box(
        "factory",
        9.6,
        1.4,
        4,
        1.5,
        "AbstractExperimentFactory",
        "Supplies the parser, planner and step map.\nProviders assemble concrete dependencies.",
    )
    d.arrow("registry", "provider", horizontal=True)
    d.arrow("provider", "factory", horizontal=True)
    d.box(
        "config",
        0.4,
        3.65,
        4,
        2,
        "ExperimentConfigService",
        "ConfigLoader → LoadedConfig\n"
        "ConfigPathResolver → normalized RawConfig\n"
        "AbstractConfigParser → typed config\n"
        "Paths resolve from the configuration file.",
    )
    d.box(
        "runner",
        4.95,
        3.65,
        4.1,
        2,
        "ConfiguredExperimentRunner",
        "Reserves registration; records execution.\n"
        "Opens history separately from runtime.\n"
        "Obtains the plan and available steps.\n"
        "Persists success or failure after runtime closes.",
    )
    d.box(
        "executor",
        9.6,
        3.65,
        4,
        2,
        "SequentialExperimentExecutor",
        "Executes ExperimentPlan items in order.\n"
        "Each item selects a step and its task.\n"
        "AbstractExperimentStep executes the task.\n"
        "Step order belongs to the kind's planner.",
    )
    d.arrow("config", "runner", "config", horizontal=True)
    d.arrow("runner", "executor", "plan", horizontal=True)
    d.box(
        "dao",
        4.95,
        6.4,
        4.1,
        1.4,
        "Persistence contracts",
        "Abstract*DAO: checkpoints, results, history.\nSQLAlchemy implementations own sessions.",
    )
    d.box(
        "batch",
        9.6,
        6.4,
        4,
        1.4,
        "BatchRunner / Scheduler",
        "Reader → optional processor → writer\nBounded reads, pending work and writes.",
    )
    d.arrow("runner", "dao", "history / planning")
    d.arrow("executor", "batch", "steps may use")
    d.note(
        0.4,
        6.55,
        "Built-in providers\nTime complexity · Critical value\nPower · Efficiency\nThe registry is open to extensions.",
    )
    d.note(0.4, 8.25, "Arrows show selection, supplied data or use; they do not represent class inheritance.")
    d.save("experiment_architecture")


def lifecycle() -> None:
    """Document durable history and the independent read-only planning scope."""
    d = Diagram("Execution lifecycle", "ConfiguredExperimentRunner and SQLAlchemyExperimentProvider", 12, 11.4)
    rows = [
        ("config", "1  Parse and validate", "Load → resolve file-relative paths → Pydantic config"),
        ("lock", "2  Reserve the experiment name", "Registry execution scope protects run / delete concurrency."),
        (
            "history",
            "3  Open history and persist running",
            "Allocate execution_id; commit config snapshot and start time.",
        ),
        ("runtime", "4  Open runtime", "Claim database identity; assemble planner and step implementations."),
        ("plan", "5  Plan, then execute", "Read checkpoints → ordered tasks → execute registered steps."),
        ("close", "6  Close runtime resources", "Collect report paths; close computation and storage scopes."),
        ("finish", "7  Persist final status", "succeeded + reports, or failed + traceback and finish time."),
    ]
    for index, (key, title, body) in enumerate(rows):
        d.box(key, 0.4, 1.4 + index * 1.3, 7.1, 0.95, title, body)
        if index:
            d.arrow(rows[index - 1][0], key)
    d.box(
        "inspect",
        8.1,
        1.4,
        3.5,
        2.1,
        "experiment plan CONFIG",
        "Uses open_planner(config).\nReads existing state only.\nDoes not create storage or\ncomputation components.",
    )
    d.box(
        "failure",
        8.1,
        4.0,
        3.5,
        2.1,
        "Failure after history.start",
        "Runtime setup, execution and\n"
        "resource-close errors are recorded\n"
        "through the still-open history scope.\n"
        "No history commit → no execution.",
    )
    d.box(
        "crash",
        8.1,
        6.6,
        3.5,
        1.6,
        "Process termination",
        "An abrupt process exit can leave\nthe execution status running.\nHistory survives reuse / overwrite.",
    )
    d.note(
        0.4,
        10.7,
        "The registry scope and the independent history scope remain open around runtime setup, execution and cleanup.",
    )
    d.save("execution_lifecycle")


def database() -> None:
    """Read actual SQLAlchemy column names and distinguish external references."""
    d = Diagram(
        "Storage schema", "Columns from ORM metadata · PK = primary key · ? = nullable · UQ = unique column", 17, 17.2
    )
    positions = {
        "experiments": (0.4, 1.65, 5.1, 3.3),
        "experiment_identity": (6.0, 1.65, 5.1, 1.3),
        "experiment_execution": (11.6, 1.65, 5.0, 4.1),
        "generated_sample": (0.4, 6.3, 5.1, 2.5),
        "time_complexity_result": (0.4, 9.35, 5.1, 3.9),
        "power_calibration": (6.0, 6.3, 5.1, 3.1),
        "power_result": (6.0, 9.95, 5.1, 2.1),
        "power_execution_result": (6.0, 12.6, 5.1, 3.2),
        "critical_value_reference": (11.6, 6.3, 5.0, 1.8),
        "efficiency_result": (11.6, 10.4, 5.0, 2.1),
    }
    for name, (x, y, w, h) in positions.items():
        table = ORMBase.metadata.tables[name]
        fields = []
        for column in table.columns:
            flags = "PK " if column.primary_key else ""
            flags += "UQ " if column.unique else ""
            nullable = " ?" if column.nullable else ""
            fields.append(f"{flags}{column.name}: {column.type}{nullable}")
        d.box(name, x, y, w, h, name, "\n".join(fields))
    d.note(0.4, 1.17, "USER REGISTRY DATABASE")
    d.note(6.0, 1.17, "EXPERIMENT DATABASE · tables are created as required by the provider")
    d.box(
        "catalog",
        11.6,
        8.65,
        5.0,
        1.2,
        "pysatl-criterion catalog / archive",
        "Owns immutable calculations and distributions.\nLibrary schema is outside this ORM metadata.",
    )
    d.arrow("power_result", "power_execution_result", "result_id", dashed=True)
    d.arrow("critical_value_reference", "catalog", "calculation_id", dashed=True)
    d.arrow("experiment_identity", "experiment_execution", "name", horizontal=True, dashed=True)
    d.arrow("generated_sample", "time_complexity_result", "sample key", dashed=True)
    d.note(
        6.0,
        3.5,
        "Logical ownership\n"
        "Every experiment table stores experiment_name.\n"
        "The registry stores the configuration path and DB URL.\n"
        "There are no declared SQL foreign keys here;\n"
        "dashed arrows show selected logical references.",
    )
    d.note(
        11.6,
        13.0,
        "Result provenance\n"
        "Power result_id encodes sample range and calibration.\n"
        "Power runs link to new and reused aggregates.\n"
        "Hodges–Lehmann uses the latest successful run.\n"
        "These are not SQL foreign-key relationships.",
    )
    d.note(
        0.4,
        16.1,
        "Full delete removes experiment-owned rows, configuration and registration; reports, "
        "the database file and shared library catalog remain.\n"
        "Overwrite retains registration, database identity and execution history. Lock "
        "coordination uses separate SQLite files, not these result tables.",
    )
    d.save("database_schema")


def experiment_flow(
    name: str,
    title: str,
    calculation: str,
    detail: str,
    storage: str,
    reuse: str,
    *,
    binding: tuple[str, str] | None = None,
) -> None:
    """Render one kind's planned step order with separate data responsibilities."""
    extra = 1.45 if binding else 0.0
    d = Diagram(
        title,
        "Concrete planner output · deletion is conditional · one report task per configured report",
        12,
        9.7 + extra,
    )
    boxes = [
        ("planner", "Plan from config + checkpoints", "Resolve identities; read saved keys without mutating data."),
        (
            "delete",
            "Delete owned data  [overwrite only]",
            "Subsequent work is planned against the expected cleared state.",
        ),
        ("generate", "Generate missing samples", "Bounded generation / writes → generated_sample"),
        ("calculate", calculation, detail),
        ("reports", "Build reports sequentially", "Read saved results; render every selected template to HTML / PDF."),
    ]
    if binding:
        boxes.insert(-1, ("bind", *binding))
    for index, (key, heading, body) in enumerate(boxes):
        height = 1.65 if key == "calculate" else 1.05
        y = {"reports": 8.0 + extra, "bind": 8.0}.get(key, 1.4 + index * 1.45)
        d.box(key, 0.4, y, 7.1, height, heading, body)
        if index:
            d.arrow(boxes[index - 1][0], key)
    d.box("storage", 8.1, 1.4, 3.5, 2.5, "Result storage", storage)
    d.box("reuse", 8.1, 4.5, 3.5, 2.5, "Reuse", reuse)
    d.note(
        0.4,
        9.25 + extra,
        "This order belongs to this experiment kind. Other providers can supply different steps and dependencies.",
    )
    d.save(name)


def main() -> None:
    """Regenerate the maintained diagrams without opening experiment storage."""
    plt.rcParams.update({"font.family": "DejaVu Sans", "svg.fonttype": "none", "svg.hashsalt": "pysatl-diagrams"})
    architecture()
    lifecycle()
    database()
    experiment_flow(
        "time_complexity_flow",
        "Time complexity: planned work",
        "Measure criterion execution time",
        "Isolated process sessions; measurements do not run concurrently.\n"
        "Read saved samples → timing blocks → bounded result writes.",
        "generated_sample\nRetained input observations\n\ntime_complexity_result\nRaw timing blocks / call counts",
        "Plan only missing samples\n"
        "and exact timing checkpoints.\n"
        "Measurement identity includes\n"
        "protocol and environment.\n"
        "Reports use saved timing blocks.",
    )
    experiment_flow(
        "critical_value_flow",
        "Critical values: planned work",
        "Calculate / reference critical bounds",
        "Read samples in batches; supply statistics to pysatl-criterion.\n"
        "The library accepts a source and archives its critical bounds.",
        "generated_sample\nLocal null samples\n\ncritical_value_reference\nLinks to library calculation IDs",
        "Reuse retained local samples.\n"
        "Library may accept an existing\n"
        "equal-count or larger source.\n"
        "Reports read immutable archives.\n"
        "Shared catalog survives deletion.",
    )
    experiment_flow(
        "power_flow",
        "Power: planned work",
        "Freeze calibration, then calculate power",
        "Restore frozen bounds, or resolve and durably freeze new bounds.\n"
        "Read samples → criterion → rejection counts; save aggregates.",
        "generated_sample\n"
        "Observations under the alternative\n"
        "\n"
        "power_calibration: frozen bounds\n"
        "power_result: binomial counts\n"
        "power_execution_result: run references",
        "Retain frozen calibrations\n"
        "and completed aggregates.\n"
        "Recompute incomplete aggregates\n"
        "from saved samples.\n"
        "No intermediate statistic table.",
        binding=(
            "Bind results to this execution",
            "Record references to all new and reused aggregates in one transaction.",
        ),
    )
    efficiency()


def efficiency() -> None:
    """Show secondary analysis without imposing a generation stage."""
    d = Diagram(
        "Efficiency: analysis of saved power results",
        "No sample-generation step is needed for this experiment kind",
        12,
        7.9,
    )
    steps = [
        (
            "source",
            "Select the latest successful power execution",
            "Check stored bindings, scenario, significance levels and sample sizes.",
        ),
        (
            "delete",
            "Delete owned efficiency estimates  [overwrite only]",
            "Source power results and their frozen calibration are preserved.",
        ),
        (
            "calculate",
            "Calculate efficiency estimates",
            "Read bound aggregates and save estimates with their source execution ID.",
        ),
        ("report", "Build reports sequentially", "One task per configured report; HTML or PDF output."),
    ]
    for index, (key, title, body) in enumerate(steps):
        d.box(key, 0.4, 1.4 + index * 1.45, 8.0, 1.05, title, body)
        if index:
            d.arrow(steps[index - 1][0], key)
    d.box(
        "storage",
        9.0,
        1.4,
        2.6,
        2.0,
        "efficiency_result",
        "experiment_name + result_id\nsource_execution_id\nestimate_json",
    )
    d.note(
        0.4,
        7.3,
        "Source power history and aggregates are read through persistence abstractions; no new"
        " critical-value simulation is planned.",
    )
    d.save("efficiency_flow")


if __name__ == "__main__":
    main()
