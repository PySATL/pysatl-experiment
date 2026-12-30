"""Generate current-architecture diagrams as PNG (for docx) and .drawio (editable).

The draw.io file contains C1/C2, lifecycle, C3/C4, a complete class inventory,
per-package class diagrams, and the repository's architecture/schema views.
Run: python design-docs/current/diagrams/generate_diagrams.py
"""

import html
from collections.abc import Sequence
from pathlib import Path

import matplotlib


matplotlib.use("Agg")
import matplotlib.pyplot as plt
from class_diagrams import DiagramSpec, build_class_diagrams, write_class_inventory
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


OUT = Path(__file__).parent
PROJECT = OUT.resolve().parents[2]
SOURCE_ROOT = PROJECT / "src" / "pysatl_experiment"

# palette
C_EXT = "#fde9d9"  # external
C_CLI = "#dae8fc"  # cli
C_CFG = "#d5e8d4"  # configuration
C_RUN = "#fff2cc"  # execution
C_DB = "#e1d5e7"  # persistence
C_REP = "#f8cecc"  # reporting
STROKE = "#56718b"


def box(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lines: Sequence[str] = (),
    fill: str = "#ffffff",
    dashed: bool = False,
) -> DiagramSpec:
    """Describe one positioned diagram box."""
    return dict(x=x, y=y, w=w, h=h, title=title, lines=lines, fill=fill, dashed=dashed)


def edge(src: tuple[float, float], dst: tuple[float, float], label: str = "", style: str = "-") -> DiagramSpec:
    """Describe an edge between points in the diagram coordinate space."""
    return dict(src=src, dst=dst, label=label, style=style)


D_C1 = dict(
    title="C1 — Контекст системы (текущая архитектура)",
    size=(13, 8),
    boxes=[
        box(0.4, 5.6, 3.0, 1.6, "Исследователь /\nинтегратор", ["CLI, интерактивный", "мастер, Python API"], C_EXT),
        box(0.4, 3.2, 3.0, 1.4, "DevOps", ["Docker / docker compose,", "том user_data"], C_EXT),
        box(
            4.6,
            3.0,
            4.4,
            4.2,
            "PySATL Experiment",
            [
                "experiment run / init / validate / plan",
                "register / list / show / delete",
                "runs / catalog / config",
                "",
                "5 видов: time_complexity, critical_value,",
                "power, efficiency, generation_only",
            ],
            "#ffffff",
        ),
        box(
            10.2,
            5.8,
            2.6,
            1.5,
            "pysatl-criterion",
            ["внешняя библиотека (PyPI)", "критерии, каталог,", "квантили и архивы"],
            C_EXT,
        ),
        box(10.2, 3.8, 2.6, 1.3, "БД результатов", ["SQLAlchemy:", "SQLite / серверные СУБД"], C_DB),
        box(10.2, 2.0, 2.6, 1.2, "Реестр пользователя", ["~/.pysatl-experiment/", "registry.sqlite"], C_DB),
        box(
            4.6,
            1.2,
            4.4,
            1.4,
            "Файловая система",
            ["конфиги JSON/YAML, шаблоны Jinja,", "отчёты HTML/PDF, ресурсы пакета"],
            C_EXT,
        ),
    ],
    edges=[
        edge((3.4, 6.4), (4.6, 6.4), "команды"),
        edge((3.4, 3.9), (4.6, 3.9), "запуск"),
        edge((9.0, 6.6), (10.2, 6.6), "статистики,"),
        edge((9.0, 6.2), (10.2, 6.2), "каталог"),
        edge((9.0, 4.5), (10.2, 4.5), "DAO"),
        edge((9.0, 3.6), (10.2, 2.6), "регистрация, блокировки"),
        edge((6.8, 3.4), (6.8, 2.6), "чтение/запись"),
    ],
)

D_C2 = dict(
    title="C2 — Контейнеры и компоненты пакета pysatl_experiment",
    size=(14, 9),
    boxes=[
        box(
            0.3,
            6.6,
            3.4,
            2.0,
            "cli",
            [
                "create_cli / CLIApplication",
                "команды-адаптеры Click",
                "interactive: ConfigurationWizard",
                "output, прогресс Rich",
            ],
            C_CLI,
        ),
        box(
            4.1,
            6.6,
            3.6,
            2.0,
            "configuration + service/configuration",
            [
                "ConfigLoader → RawConfig",
                "ConfigPathResolver",
                "парсеры *ConfigParser (Pydantic)",
                "ConfigDocumentWriter",
            ],
            C_CFG,
        ),
        box(
            8.1,
            6.6,
            3.4,
            2.0,
            "factory/provider",
            [
                "ExperimentProviderRegistry",
                "AbstractExperimentProvider",
                "SQLAlchemyExperimentProvider",
                "5 провайдеров видов",
            ],
            C_RUN,
        ),
        box(
            11.9,
            6.6,
            2.0,
            2.0,
            "types",
            ["*ExperimentConfig", "Sample, Task/Spec/", "Key/Query/Context", "StepStatus"],
            "#ffffff",
        ),
        box(
            0.3,
            3.9,
            3.4,
            2.2,
            "service/planning",
            ["AbstractExperimentPlanner", "планировщики видов", "CheckpointRangePlanner", "ExperimentPlanBuilder"],
            C_RUN,
        ),
        box(
            4.1,
            3.9,
            3.6,
            2.2,
            "service/execution + steps",
            [
                "ConfiguredExperimentRunner",
                "исполнитель плана",
                "шаги AbstractExperimentStep",
                "reader→processor→writer",
            ],
            C_RUN,
        ),
        box(
            8.1,
            3.9,
            3.4,
            2.2,
            "service: предметные сервисы",
            [
                "generation, power, critical_value,",
                "efficiency, measurement, deletion",
                "HodgesLehmannEstimator",
                "NormalLocationScaleExponent",
            ],
            C_RUN,
        ),
        box(
            11.9,
            3.9,
            2.0,
            2.2,
            "service/reporting",
            ["JinjaReportPublisher", "PDF-конвертер", "artifact resolver"],
            C_REP,
        ),
        box(
            0.3, 1.0, 3.4, 2.2, "persistence", ["контракты DAO", "SQLAlchemy-реализации", "ORM-модели", "queries"], C_DB
        ),
        box(
            4.1,
            1.0,
            3.6,
            2.2,
            "Реестр и блокировки",
            [
                "SQLAlchemyExperimentRegistryDAO",
                "ExperimentRegistrationORM",
                "SQLAlchemyExperimentLock",
                "PYSATL_EXPERIMENT_REGISTRY",
            ],
            C_DB,
        ),
        box(
            8.1,
            1.0,
            3.4,
            2.2,
            "parallel + loggers",
            ["ProcessPoolExecutor", "BatchRunnerFactory", "JSON/Rich-логирование", "AbstractProgressObserver"],
            "#ffffff",
        ),
        box(11.9, 1.0, 2.0, 2.2, "resources", ["шаблоны отчётов", "starter-конфиги", "ресурсы пакета"], C_REP),
    ],
    edges=[
        edge((2.0, 6.6), (2.0, 6.1), ""),
        edge((3.7, 7.6), (4.1, 7.6), ""),
        edge((7.7, 7.6), (8.1, 7.6), ""),
        edge((5.9, 6.6), (5.9, 6.1), ""),
        edge((9.8, 6.6), (9.8, 6.1), ""),
        edge((2.0, 3.9), (2.0, 3.2), ""),
        edge((5.9, 3.9), (5.9, 3.2), ""),
        edge((9.8, 3.9), (9.8, 3.2), ""),
        edge((12.9, 3.9), (12.9, 3.2), ""),
        edge((11.5, 7.6), (11.9, 7.6), ""),
    ],
)

D_RUN = dict(
    title="Жизненный цикл `experiment run CONFIG` (execution_id, план, шаги)",
    size=(14, 7.5),
    boxes=[
        box(
            0.3,
            5.4,
            2.9,
            1.5,
            "1. Конфигурация",
            ["ConfigLoader → RawConfig", "PathResolver → парсер", "Pydantic-валидация"],
            C_CFG,
        ),
        box(
            3.7,
            5.4,
            2.9,
            1.5,
            "2. Реестр + блокировка",
            ["резерв имени и вида", "SQLAlchemyExperimentLock", "execution_id до runtime"],
            C_DB,
        ),
        box(
            7.1,
            5.4,
            2.9,
            1.5,
            "3. История: running",
            ["experiment_execution", "отдельная транзакция", "снимок конфига, start"],
            C_DB,
        ),
        box(
            10.5,
            5.4,
            3.2,
            1.5,
            "4. Runtime + план",
            ["open_history / open", "планировщик читает БД", "reuse / overwrite"],
            C_RUN,
        ),
        box(
            0.3,
            2.7,
            2.9,
            1.6,
            "5. Шаг удаления",
            ["только при overwrite", "scoped, owned_tables", "каталог criterion сохраняется"],
            C_REP,
        ),
        box(3.7, 2.7, 2.9, 1.6, "6. Генерация", ["недостающие диапазоны", "Sample, пачки", "чекпоинты"], C_RUN),
        box(
            7.1,
            2.7,
            2.9,
            1.6,
            "7. Полезная работа",
            ["замеры / крит. значения /", "мощность / efficiency", "порционно, параллельно"],
            C_RUN,
        ),
        box(
            10.5,
            2.7,
            3.2,
            1.6,
            "8. Отчёты (последовательно)",
            ["JinjaReportPublisher", "NAME-REPORT_ID.html/.pdf", "пути в истории"],
            C_REP,
        ),
        box(
            4.6,
            0.3,
            4.8,
            1.4,
            "9. Финал истории",
            ["succeeded | failed + traceback, finished_at", "при аварии процесса остаётся running"],
            C_DB,
        ),
    ],
    edges=[
        edge((3.2, 6.15), (3.7, 6.15), ""),
        edge((6.6, 6.15), (7.1, 6.15), ""),
        edge((10.0, 6.15), (10.5, 6.15), ""),
        edge((12.1, 5.4), (1.75, 4.3), "план"),
        edge((3.2, 3.5), (3.7, 3.5), ""),
        edge((6.6, 3.5), (7.1, 3.5), ""),
        edge((10.0, 3.5), (10.5, 3.5), ""),
        edge((12.1, 2.7), (8.0, 1.7), ""),
        edge((1.75, 2.7), (5.6, 1.7), "ошибка → failed"),
    ],
)

DIAGRAMS = [("c1_context", D_C1), ("c2_components", D_C2), ("run_lifecycle", D_RUN)]

D_C3_EXEC = dict(
    title="C3 — Компоненты подсистемы выполнения",
    size=(14, 8.5),
    boxes=[
        box(
            0.3,
            6.4,
            3.2,
            1.5,
            "ConfiguredExperimentRunner",
            ["execution_id, резерв имени", "open_history → running", "open runtime → план → шаги"],
            C_CLI,
        ),
        box(
            4.1,
            6.4,
            3.4,
            1.5,
            "ExperimentRunService",
            ["ExperimentConfigService", "координация жизненного цикла", "финал истории"],
            C_RUN,
        ),
        box(
            8.1,
            6.4,
            3.4,
            1.5,
            "ExperimentInspectionService",
            ["read-only план", "история: latest/pages", "экспорт конфигурации"],
            C_CLI,
        ),
        box(
            0.3,
            3.9,
            3.2,
            1.8,
            "Планировщики видов",
            [
                "TimeComplexityExperimentPlanner",
                "CriticalValueExperimentPlanner",
                "PowerExperimentPlanner / EfficiencyExperimentPlanner",
                "GenerationOnlyExperimentPlanner",
            ],
            C_RUN,
        ),
        box(
            4.1,
            3.9,
            3.4,
            1.8,
            "Построение плана",
            ["ExperimentPlanBuilder", "CheckpointRangePlanner", "MissingRangePlanner", "PlanItemSequence (метаданные)"],
            C_RUN,
        ),
        box(
            8.1,
            3.9,
            3.4,
            1.8,
            "Исполнители",
            [
                "SequentialExperimentExecutor",
                "ProgressExperimentExecutor",
                "ProgressExperimentStep",
                "порядок — из плана вида",
            ],
            C_RUN,
        ),
        box(
            0.3,
            1.0,
            4.4,
            2.2,
            "Шаги (AbstractExperimentStep)",
            [
                "GenerationStep / LabelledGenerationStep",
                "TimeComplexityMeasurementStep",
                "CriticalValueExperimentStep / PowerExperimentStep",
                "EfficiencyCalculationStep / BahadurCalculationStep",
            ],
            C_CFG,
        ),
        box(
            5.3,
            1.0,
            3.6,
            2.2,
            "Шаги отчётов и удаления",
            [
                "TimeComplexity/Power/CriticalValue/",
                "EfficiencyReportStep",
                "TimeComplexity/Power/CriticalValue/",
                "EfficiencyDeletionStep",
            ],
            C_REP,
        ),
        box(
            9.5,
            1.0,
            4.0,
            2.2,
            "Предметные сервисы",
            [
                "PowerCalibrationService / PowerCalculationService",
                "CriticalValueCalculationService",
                "HodgesLehmannEstimator + аналитические",
                "показатели (AbstractAnalyticExponent)",
            ],
            C_DB,
        ),
    ],
    edges=[
        edge((3.5, 7.15), (4.1, 7.15), ""),
        edge((1.9, 6.4), (1.9, 5.7), "план"),
        edge((3.5, 4.8), (4.1, 4.8), ""),
        edge((7.5, 4.8), (8.1, 4.8), ""),
        edge((9.8, 3.9), (2.5, 3.2), "задания"),
        edge((9.8, 3.9), (7.1, 3.2), ""),
        edge((4.7, 2.1), (5.3, 2.1), ""),
        edge((8.9, 2.1), (9.5, 2.1), "DAO/сервисы"),
        edge((5.8, 6.4), (5.8, 5.7), ""),
    ],
)

D_C3_CFG = dict(
    title="C3 — Конфигурационная цепочка и хранение",
    size=(14, 8),
    boxes=[
        box(
            0.3,
            5.6,
            3.2,
            1.7,
            "ConfigLoader",
            ["JsonConfigReader", "YamlConfigReader", "+ пользовательские форматы"],
            C_CFG,
        ),
        box(
            4.1,
            5.6,
            3.2,
            1.7,
            "RawConfig / LoadedConfig",
            ["исходные данные", "+ абсолютный source_path", "без бизнес-логики"],
            C_CFG,
        ),
        box(
            7.9,
            5.6,
            3.2,
            1.7,
            "ConfigPathResolver",
            ["пути от каталога конфига", "SQLite URL, template_path", "results_path"],
            C_CFG,
        ),
        box(
            0.3,
            3.4,
            3.2,
            1.8,
            "Парсеры (Pydantic)",
            [
                "TimeComplexityConfigParser",
                "CriticalValueConfigParser",
                "PowerConfigParser / EfficiencyConfigParser",
                "GenerationOnlyConfigParser",
            ],
            C_CFG,
        ),
        box(
            4.1,
            3.4,
            3.2,
            1.8,
            "*ExperimentConfig",
            ["AbstractExperimentConfig", "ConfigModel", "провалидированная модель", "= внутренний конфиг"],
            "#ffffff",
        ),
        box(
            7.9,
            3.4,
            3.2,
            1.8,
            "ConfigDocumentWriter",
            ["init / экспорт снимка", "сменяемые сериализаторы", "эксклюзивное создание"],
            C_CFG,
        ),
        box(
            0.3,
            0.8,
            4.2,
            2.0,
            "DAO-контракты + SQLAlchemy",
            ["выборки, замеры, калибровки", "power_result, efficiency_result", "critical_value_reference"],
            C_DB,
        ),
        box(
            5.0,
            0.8,
            3.2,
            2.0,
            "История и реестр",
            ["experiment_execution", "ExperimentRegistrationORM", "registry.sqlite", "SQLAlchemyExperimentLock"],
            C_DB,
        ),
        box(
            8.8, 0.8, 3.2, 2.0, "pysatl-criterion", ["каталог источников", "квантили, архивы", "внешняя граница"], C_EXT
        ),
    ],
    edges=[
        edge((3.5, 6.45), (4.1, 6.45), ""),
        edge((7.3, 6.45), (7.9, 6.45), ""),
        edge((9.5, 5.6), (1.9, 5.2), ""),
        edge((3.5, 4.3), (4.1, 4.3), ""),
        edge((7.3, 4.3), (7.9, 4.3), ""),
        edge((1.9, 3.4), (2.4, 2.8), "DAO"),
        edge((5.7, 3.4), (6.6, 2.8), "снимок"),
        edge((8.2, 1.8), (8.8, 1.8), "ссылки"),
    ],
)

D_C4_PROV = dict(
    title="C4 — Код-уровень: провайдеры и шаги (пунктир = наследование)",
    size=(15, 9.5),
    boxes=[
        box(
            4.6,
            7.4,
            4.6,
            1.5,
            "«abstract» AbstractExperimentProvider",
            ["kind / create_config_parser()", "owned_tables / assemble(...)", "open_history() / open_components()"],
            "#ffffff",
        ),
        box(
            4.6,
            5.4,
            4.6,
            1.4,
            "SQLAlchemyExperimentProvider[ConfigT]",
            ["storage_connection / open_planner", "inspection + execution scopes", "deletion_handler"],
            "#ffffff",
        ),
        box(
            10.4, 7.4, 4.2, 1.5, "«abstract» AbstractExperimentStep", ["run(task)", "задание из плана вида"], "#ffffff"
        ),
        box(
            10.4,
            5.4,
            4.2,
            1.4,
            "Конкретные шаги",
            ["GenerationStep / MeasurementStep", "*ExperimentStep / *CalculationStep", "*ReportStep / *DeletionStep"],
            C_CFG,
        ),
        box(0.2, 2.6, 2.8, 1.7, "TimeComplexityExperimentProvider", ["замеры + отчёты"], C_RUN),
        box(3.2, 2.6, 2.8, 1.7, "CriticalValueExperimentProvider", ["ссылки на архивы"], C_RUN),
        box(6.2, 2.6, 2.8, 1.7, "PowerExperimentProvider", ["calibration + results"], C_RUN),
        box(9.2, 2.6, 2.8, 1.7, "EfficiencyExperimentProvider", ["HL + Bahadur", "аналитический KL"], C_RUN),
        box(12.2, 2.6, 2.8, 1.7, "GenerationOnlyExperimentProvider", ["размеченные выборки", "Python reader"], C_RUN),
    ],
    edges=[
        edge((6.9, 5.4), (6.9, 4.3), "", "--"),
        edge((1.6, 4.3), (5.6, 5.4), "", "--"),
        edge((4.6, 4.3), (6.2, 5.4), "", "--"),
        edge((7.6, 4.3), (7.0, 5.4), "", "--"),
        edge((10.6, 4.3), (7.8, 5.4), "", "--"),
        edge((13.6, 4.3), (8.6, 5.4), "", "--"),
        edge((12.5, 7.4), (12.5, 6.8), "", "--"),
        edge((6.9, 7.4), (6.9, 6.8), "", "--"),
    ],
)

D_C4_CFG = dict(
    title="C4 — Код-уровень: конфиги, Sample, DAO (пунктир = наследование)",
    size=(14, 8),
    boxes=[
        box(0.3, 5.9, 3.0, 1.2, "ConfigModel", ["общие настройки Pydantic"], "#ffffff"),
        box(4.0, 5.9, 3.6, 1.2, "AbstractExperimentConfig", ["общие поля конфигов"], "#ffffff"),
        box(
            0.2, 3.6, 2.65, 1.6, "TimeComplexityExperimentConfig", ["scenarios: distribution", "→ свои критерии"], C_CFG
        ),
        box(
            3.0,
            3.6,
            2.65,
            1.6,
            "CriticalValueExperimentConfig",
            ["significance_levels", "catalog_max_statistics"],
            C_CFG,
        ),
        box(5.8, 3.6, 2.65, 1.6, "PowerExperimentConfig", ["calibration_min_samples", "execute / reports"], C_CFG),
        box(8.6, 3.6, 2.65, 1.6, "EfficiencyExperimentConfig", ["HL / Bahadur", "power или null trials"], C_CFG),
        box(11.4, 3.6, 2.65, 1.6, "GenerationOnlyExperimentConfig", ["labelled distributions", "без отчётов"], C_CFG),
        box(
            0.3,
            0.9,
            3.4,
            1.8,
            "Sample (types/sample.py)",
            ["неизменяемые наблюдения", "размерность/конечность", "sample.values на границах"],
            "#ffffff",
        ),
        box(
            4.4,
            0.9,
            4.2,
            1.8,
            "Типы результатов",
            ["EfficiencyEstimate: rho, se, CI,", "points, analytic: float|None", "PowerPoint / EfficiencyCurve"],
            "#ffffff",
        ),
        box(
            9.3,
            0.9,
            4.2,
            1.8,
            "ORM / DAO",
            ["EfficiencyResultORM + DAO", "PowerResultORM, ExperimentExecution", "ExperimentRegistrationORM"],
            C_DB,
        ),
    ],
    edges=[
        edge((5.8, 5.9), (5.8, 5.2), "", "--"),
        edge((1.5, 5.2), (4.6, 5.9), "", "--"),
        edge((4.3, 5.2), (5.2, 5.9), "", "--"),
        edge((7.1, 5.2), (5.8, 5.9), "", "--"),
        edge((9.9, 5.2), (6.4, 5.9), "", "--"),
        edge((12.7, 5.2), (7.0, 5.9), "", "--"),
        edge((2.0, 7.1), (4.0, 6.5), "", "--"),
    ],
)

DIAGRAMS += [
    ("c3_execution", D_C3_EXEC),
    ("c3_configuration", D_C3_CFG),
    ("c4_providers_steps", D_C4_PROV),
    ("c4_configuration_types", D_C4_CFG),
]
DIAGRAMS += build_class_diagrams(SOURCE_ROOT)


def render_png(name: str, spec: DiagramSpec) -> None:
    """Render one diagram specification as a PNG image."""
    w_in, h_in = spec["size"]
    fig, ax = plt.subplots(figsize=(w_in, h_in), dpi=150)
    ax.set_xlim(0, w_in)
    ax.set_ylim(0, h_in)
    ax.axis("off")
    ax.text(0.05, h_in - 0.25, spec["title"], fontsize=15, fontweight="bold", color="#20344b", va="top")
    for b in spec["boxes"]:
        ax.add_patch(
            FancyBboxPatch(
                (b["x"], b["y"]),
                b["w"],
                b["h"],
                boxstyle="round,pad=0.03,rounding_size=0.08",
                linewidth=1.4,
                edgecolor=STROKE,
                facecolor=b["fill"],
                linestyle="--" if b["dashed"] else "-",
            )
        )
        title_size = 10.5 if len(b["title"]) <= 30 else 8.3
        ax.text(
            b["x"] + b["w"] / 2,
            b["y"] + b["h"] - 0.18,
            b["title"],
            ha="center",
            va="top",
            fontsize=title_size,
            fontweight="bold",
            color="#20344b",
        )
        body = "\n".join(b["lines"])
        ax.text(
            b["x"] + 0.12,
            b["y"] + b["h"] - 0.62,
            body,
            ha="left",
            va="top",
            fontsize=b.get("body_fontsize", 8.6),
            color="#365b7c",
            linespacing=1.15,
        )
    for e in spec["edges"]:
        dashed = e.get("style") == "--"
        ax.add_patch(
            FancyArrowPatch(
                e["src"],
                e["dst"],
                arrowstyle="-|>",
                mutation_scale=16,
                linewidth=1.2,
                color=STROKE,
                shrinkA=2,
                shrinkB=2,
                linestyle="--" if dashed else "-",
                connectionstyle="arc3,rad=0.0",
            )
        )
        if e["label"]:
            mx, my = (e["src"][0] + e["dst"][0]) / 2, (e["src"][1] + e["dst"][1]) / 2
            ax.text(
                mx,
                my + 0.12,
                e["label"],
                fontsize=8,
                color="#365b7c",
                ha="center",
                bbox=dict(facecolor="white", edgecolor="none", pad=1.0),
            )
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def render_drawio() -> None:
    """Write all diagram specifications to an editable draw.io file."""
    import re as _re
    import urllib.parse

    pages = []
    scale = 70  # px per unit
    for name, spec in DIAGRAMS:
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        n = 0

        def pt(p: tuple[float, float], height: float = spec["size"][1]) -> str:
            return f'x="{p[0] * scale:.0f}" y="{(height - p[1]) * scale:.0f}"'

        for b in spec["boxes"]:
            n += 1
            value = "&lt;b&gt;" + html.escape(b["title"]).replace("\n", "&lt;br&gt;") + "&lt;/b&gt;"
            if b["lines"]:
                value += "&lt;br&gt;" + "&lt;br&gt;".join(html.escape(line) for line in b["lines"])
            style = (
                "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=top;"
                "spacingLeft=8;spacingTop=6;fontSize=12;arcSize=4;"
                f"fillColor={b['fill']};strokeColor={STROKE};"
            )
            cells.append(
                f'<mxCell id="b{n}" value="{value}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{b["x"] * scale:.0f}" y="{(spec["size"][1] - b["y"] - b["h"]) * scale:.0f}" '
                f'width="{b["w"] * scale:.0f}" height="{b["h"] * scale:.0f}" as="geometry"/></mxCell>'
            )
        for i, e in enumerate(spec["edges"]):
            value = html.escape(e["label"])
            dashed = "dashed=1;" if e.get("style") == "--" else ""
            style = (
                "edgeStyle=none;html=1;endArrow=block;endFill=1;strokeWidth=1.5;"
                + dashed
                + f"strokeColor={STROKE};fontSize=11;fontColor=#365b7c;labelBackgroundColor=#ffffff;"
            )
            cells.append(
                f'<mxCell id="e{i}" value="{value}" style="{style}" edge="1" parent="1">'
                f'<mxGeometry relative="1" as="geometry">'
                f'<mxPoint {pt(e["src"])} as="sourcePoint"/><mxPoint {pt(e["dst"])} as="targetPoint"/>'
                f"</mxGeometry></mxCell>"
            )
        pages.append(
            f'<diagram id="{name}" name="{name}"><mxGraphModel dx="1000" dy="600" grid="1" '
            f'gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
            f'pageScale="1" pageWidth="1169" pageHeight="827" math="0" shadow="0">'
            f"<root>{''.join(cells)}</root></mxGraphModel></diagram>"
        )

    # Repository diagrams embedded as SVG images (editable sources: *.svg next to this file).
    for svg_name in ("experiment_architecture", "database_schema"):
        svg_path = OUT / f"{svg_name}.svg"
        if not svg_path.exists():
            continue
        svg = svg_path.read_text(encoding="utf-8")
        m_w = _re.search(r'width="(\d+)"', svg)
        m_h = _re.search(r'height="(\d+)"', svg)
        w = int(m_w.group(1)) if m_w else 1600
        h = int(m_h.group(1)) if m_h else 1200
        factor = min(1.0, 1600 / w)
        w, h = int(w * factor), int(h * factor)
        data = urllib.parse.quote(svg, safe="")
        style = (
            "shape=image;verticalLabelPosition=bottom;verticalAlign=top;imageAspect=1;"
            f"aspect=fixed;image=data:image/svg+xml,{data}"
        )
        cells = (
            '<mxCell id="0"/><mxCell id="1" parent="0"/>'
            f'<mxCell id="img" value="" style="{style}" vertex="1" parent="1">'
            f'<mxGeometry x="20" y="20" width="{w}" height="{h}" as="geometry"/></mxCell>'
        )
        pages.append(
            f'<diagram id="{svg_name}" name="{svg_name}"><mxGraphModel dx="1000" dy="600" grid="1" '
            f'gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
            f'pageScale="1" pageWidth="1169" pageHeight="827" math="0" shadow="0">'
            f"<root>{cells}</root></mxGraphModel></diagram>"
        )

    xml = (
        '<mxfile host="app.diagrams.net" agent="pysatl-design-docs" version="24.0.0" type="device">'
        + "".join(pages)
        + "</mxfile>\n"
    )
    (OUT / "PySATL-experiment_architecture.drawio").write_text(xml, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    class_count = write_class_inventory(SOURCE_ROOT, OUT / "class_inventory.md")
    print("classes:", class_count)
    for name, spec in DIAGRAMS:
        render_png(name, spec)
        print("png:", name)
    render_drawio()
    print(f"drawio: PySATL-experiment_architecture.drawio ({len(DIAGRAMS) + 2} sheets)")
