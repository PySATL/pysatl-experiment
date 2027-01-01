"""Build the RU design document (.docx) for the current pysatl_experiment architecture."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor


HERE = Path(__file__).parent
DIAG = HERE / "diagrams"
OUT = HERE / "PySATL-experiment_Дизайн-документ_RU.docx"

doc = Document()
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(11)


def h(text, level=1):
    doc.add_heading(text, level=level)


def p(text, bold=False):
    par = doc.add_paragraph()
    run = par.add_run(text)
    run.bold = bold
    return par


def bullets(items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def table(headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for i, htxt in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = htxt
        for par in cell.paragraphs:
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


# ---------------- title ----------------
title = doc.add_heading("PySATL Experiment", level=0)
doc.add_heading("Формальный дизайн-документ — текущая архитектура", level=2)
p("Версия 2.1 — 30 декабря 2026. Состояние кода: main @ 2ed1762, релизная линия v1.0.0.", bold=True)
p(
    "Документ заменяет «Формальный дизайн-документ» версии 1.0 (август 2026), который описывал предыдущую реализацию. "
    "Предыдущая реализация и её тесты удалены из рабочего дерева и доступны только в истории Git; старые материалы "
    "сохранены в design-docs/legacy/. Старые конфигурации не поддерживаются, автоматическая совместимость и конвертация не предусмотрены."
)
p(
    "Источники: AGENTS.md (проектные правила), docs/architecture.md, docs/cli.md, код src/pysatl_experiment и CHANGELOG.md."
)
doc.add_page_break()

# ---------------- 1 ----------------
h("1. Назначение и цели")
p(
    "pysatl-experiment — расширяемый ООП-фреймворк для проведения статистических экспериментов над критериями "
    "согласия (goodness-of-fit). Фреймворк поставляет пять видов экспериментов:"
)
bullets(
    [
        "time_complexity — расчёт производительности (замеры времени вычисления статистик);",
        "critical_value — расчёт критических значений через библиотеку pysatl-criterion;",
        "power — расчёт мощности критериев на сохранённых выборках и зафиксированных калибровках;",
        "efficiency — оценка Hodges–Lehmann по сохранённым результатам power и оценка Бахадура по нулевым статистикам "
        "с независимыми случайными потоками и аналитическим KL-показателем;",
        "generation_only — генерация и сохранение размеченных выборок с фиксированными или случайными параметрами.",
    ]
)
p(
    "Архитектурные цели: расширяемость (новые виды экспериментов, шаги, СУБД, форматы конфигурации, шаблоны отчётов), "
    "воспроизводимость (детерминированные генераторы, снимки конфигурации, история запусков), "
    "ограниченное потребление памяти (порционная обработка), отказоустойчивость (reuse/overwrite, история выполнения), "
    "разделение ответственности (создание компонентов ≠ использование, планирование ≠ выполнение, бизнес-логика ≠ хранение)."
)

# ---------------- 2 ----------------
h("2. Актёры и сценарии использования")
table(
    ["ID", "Актёр", "Сценарий", "Реализация"],
    [
        [
            "UC-1",
            "Исследователь",
            "Создать стартовый конфиг и провалидировать: experiment init / validate",
            "cli/configuration_commands.py, ConfigurationDocumentService, ConfigDocumentWriter",
        ],
        [
            "UC-2",
            "Исследователь",
            "Собрать конфигурацию в интерактивном мастере: experiment config",
            "cli/interactive/ (ConfigurationWizard, AbstractWizardUI, потоки провайдеров)",
        ],
        [
            "UC-3",
            "Исследователь",
            "Посмотреть план без выполнения: experiment plan (read-only инспекция)",
            "cli/execution_commands.py, ExperimentInspectionService, SQLAlchemyInspectionSessionFactory",
        ],
        [
            "UC-4",
            "Исследователь",
            "Запустить эксперимент: experiment run CONFIG (все 5 видов)",
            "ConfiguredExperimentRunner, провайдеры, планировщики, шаги",
        ],
        [
            "UC-5",
            "Исследователь",
            "Зарегистрировать существующий конфиг без запуска: register; посмотреть list / show",
            "ExperimentRegistrationService, SQLAlchemyExperimentRegistryDAO",
        ],
        [
            "UC-6",
            "Исследователь",
            "Полностью удалить эксперимент: delete NAME (с подтверждением)",
            "ExperimentDeletionFacade: данные → конфиг → регистрация",
        ],
        [
            "UC-7",
            "Исследователь",
            "Повторный запуск с переиспользованием (reuse) или перезаписью (overwrite)",
            "планировщики + чекпоинты; scoped deletion-шаги",
        ],
        [
            "UC-8",
            "Исследователь",
            "Просмотреть историю запусков: runs (статусы, отчёты, traceback)",
            "AbstractExperimentExecutionReader, history_commands.py",
        ],
        ["UC-9", "Исследователь", "Интроспекция критериев: catalog", "cli/catalog_commands.py, pysatl-criterion"],
        [
            "UC-10",
            "DevOps",
            "Запуск в Docker с персистентным user_data",
            "Dockerfile (ENTRYPOINT experiment), docker-compose, общие тома блокировок",
        ],
        [
            "UC-11",
            "Интегратор",
            "Программный запуск и добавление собственного вида эксперимента",
            "CLIApplicationFactory, ExperimentProviderRegistry, AbstractExperimentProvider",
        ],
    ],
)

# ---------------- 3 ----------------
h("3. Требования")
h("3.1. Функциональные", 2)
table(
    ["ID", "Требование", "UC", "Проверка"],
    [
        [
            "FR-1",
            "CLI: init, validate, plan, run, register, list, show, delete, config, runs, catalog; валидация до запуска",
            "UC-1…UC-9",
            "tests/cli",
        ],
        [
            "FR-2",
            "Пять видов экспериментов, регистрируемые провайдерами без ветвлений в общем жизненном цикле",
            "UC-4, UC-11",
            "tests/factory, tests/service",
        ],
        [
            "FR-3",
            "Reuse: повторный запуск выполняет только недостающие чекпоинты; overwrite: scoped-очистка перед пересчётом",
            "UC-7",
            "tests/service/planning",
        ],
        [
            "FR-4",
            "Порционная обработка reader→processor→writer; параллелизм управляется конфигурацией",
            "UC-4",
            "tests/service/batch, tests/parallel",
        ],
        [
            "FR-5",
            "История: запись running до создания runtime; succeeded/failed + traceback; running при аварии процесса",
            "UC-4, UC-8",
            "tests/persistence, tests/service/execution",
        ],
        [
            "FR-6",
            "Удаление: ExperimentDeletionFacade сохраняет общий каталог criterion, отчёты и файл БД",
            "UC-6",
            "tests/service/deletion",
        ],
        [
            "FR-7",
            "PDF/HTML-отчёты по настраиваемым шаблонам; несколько отчётов на эксперимент",
            "UC-4",
            "tests/service/reporting",
        ],
        [
            "FR-8",
            "Efficiency: численная HL-оценка + аналитический KL-показатель для нормального location-scale семейства",
            "UC-4",
            "tests: test_analytic_exponent.py, test_efficiency_calculation_step.py",
        ],
    ],
)
h("3.2. Нефункциональные", 2)
table(
    ["ID", "Требование"],
    [
        [
            "NFR-1",
            "Воспроизводимость: снимок провалидированного конфига и абсолютные пути в experiment_execution; seed-генерация",
        ],
        [
            "NFR-2",
            "Ограниченная память: планы содержат метаданные диапазонов, не наблюдения; выборки читаются страницами",
        ],
        [
            "NFR-3",
            "Отказоустойчивость: независимые транзакции истории; запуск не начинается при недоступной БД истории",
        ],
        [
            "NFR-4",
            "Конкурентность: блокировка имени эксперимента через SQLAlchemyExperimentLock на время запуска/удаления",
        ],
        [
            "NFR-5",
            "Расширяемость: новый вид = один провайдер; новые СУБД/форматы/шаблоны — через абстракции и композицию",
        ],
        ["NFR-6", "Наблюдаемость: структурированное логирование (JSON/Rich), scoped-прогресс AbstractProgressObserver"],
        [
            "NFR-7",
            "Типизация: обязательные аннотации; единый тип Sample для выборок; Pydantic-конфиги как внутреннее представление",
        ],
    ],
)
p("Подробные тест-кейсы с шагами, ожидаемыми результатами и привязкой к автотестам — раздел 18.")

# ---------------- 4 ----------------
h("4. Контекст системы (C1)")
figure("c1_context.png", "Рис. 1. Контекст: актёры, внешняя библиотека pysatl-criterion, БД, реестр, файловая система.")
p(
    "Граница системы: pysatl-criterion — внешняя зависимость из PyPI (>=2.0.0,<3.0.0), владеющая критериями, каталогом источников, "
    "квантилями и архивами расчётов. Фреймворк хранит у себя выборки, замеры, калибровки, агрегаты мощности, "
    "результаты efficiency, ссылки на расчёты библиотеки и историю запусков."
)

# ---------------- 5 ----------------
h("5. Контейнеры и компоненты (C2)")
figure("c2_components.png", "Рис. 2. Подсистемы пакета src/pysatl_experiment.")
table(
    ["Подсистема", "Ответственность"],
    [
        [
            "cli",
            "Тонкие Click-адаптеры; create_cli(application_factory) с внедряемым composition root; интерактивный мастер; вывод и прогресс",
        ],
        [
            "configuration + service/configuration",
            "Чтение JSON/YAML (расширяемо), RawConfig, разрешение путей, Pydantic-парсеры видов, сериализация документов",
        ],
        [
            "factory",
            "CLIApplicationFactory, ExperimentProviderRegistry, абстрактные фабрики (criterion, generation, batch, runtime), TimeComplexityExperimentFactory как низкоуровневый компоновщик",
        ],
        [
            "factory/provider",
            "AbstractExperimentProvider, SQLAlchemyExperimentProvider[ConfigT], 5 провайдеров видов, ExperimentComponentsFactory",
        ],
        ["service/planning", "Планировщики видов, CheckpointRangePlanner, ExperimentPlanBuilder; только чтение БД"],
        ["service/execution", "ConfiguredExperimentRunner, исполнитель плана, шаги AbstractExperimentStep"],
        [
            "service/{generation,measurement,critical_value,power,efficiency,deletion,...}",
            "Предметная логика шагов и расчётов",
        ],
        ["service/reporting", "JinjaReportPublisher, конвертер PDF, ReportArtifactPathResolver"],
        ["persistence", "Контракты DAO, SQLAlchemy-реализации, ORM-модели, queries; реестр и блокировки"],
        ["types", "Pydantic-конфиги, Sample, Task/Spec/Key/Query/Context, StepStatus, TaskFailurePolicy"],
        [
            "parallel, loggers, system, utils",
            "ProcessPoolExecutor, batch-инфраструктура, логирование, GC, вспомогательные утилиты",
        ],
        ["resources", "Шаблоны отчётов и starter-конфиги, поставляемые один раз внутри пакета"],
    ],
)

h("5.1. C3 — компоненты выполнения", 2)
figure(
    "c3_execution.png", "Рис. 3. Компоненты подсистемы выполнения: runner, планировщики, исполнители, шаги, сервисы."
)
h("5.2. C3 — конфигурация и хранение", 2)
figure("c3_configuration.png", "Рис. 4. Конфигурационная цепочка и границы хранения.")
h("5.3. C4 — код-уровень", 2)
figure("c4_providers_steps.png", "Рис. 5. Иерархии провайдеров и шагов (пунктир — наследование).")
figure("c4_configuration_types.png", "Рис. 6. Конфиги, Sample, типы результатов и ORM/DAO.")

# ---------------- 6 ----------------
h("6. Жизненный цикл запуска")
figure("run_lifecycle.png", "Рис. 7. Последовательность experiment run CONFIG.")
bullets(
    [
        "Каждый принятый запуск с валидной конфигурацией получает execution_id до создания runtime-компонентов.",
        "Запись experiment_execution со статусом running фиксируется отдельной транзакцией (имя, вид, путь, снимок конфига, start).",
        "Runtime-фабрика предоставляет open_history(config) отдельно от open(config): история доступна даже при ошибке создания вычислительных компонентов.",
        "Планирование только читает состояние БД; при overwrite последующие задания рассчитываются на ожидаемое пустое состояние.",
        "Исполнитель связывает задания плана с шагами провайдера; порядок шагов определяется планом вида, а не общим механизмом.",
        "Отчёты строятся последовательно; имена артефактов NAME-REPORT_ID.html/.pdf, REPORT_ID — детерминированный SHA-256 префикс от execution_id.",
        "Финал: succeeded или failed + traceback; при аварийном завершении процесса запись остаётся running до явного "
        "experiment runs recover NAME под исходной блокировкой и с проверкой execution scope.",
    ]
)

# ---------------- 7 ----------------
h("7. Конфигурационная цепочка")
bullets(
    [
        "ConfigLoader читает файл и возвращает LoadedConfig (RawConfig + абсолютный source_path); формат файла отделён от валидации.",
        "ConfigPathResolver разрешает пользовательские пути относительно каталога конфигурационного файла (включая относительные SQLite URL); серверные URL не переписываются.",
        "Парсер AbstractConfigParser.parse(raw) → *ExperimentConfig: Pydantic-валидация, ошибки преобразуются в ошибки конфигурации фреймворка. Парсер не читает файлы и не обращается к реестрам pysatl-criterion.",
        "Pydantic-модель сама является внутренним конфигом (без дублирующего dataclass); общие поля — в AbstractExperimentConfig, общие настройки — ConfigModel.",
        "Чтение и валидация не создают каталоги, БД и отчёты. Экспорт конфигурации — ConfigDocumentWriter со сменяемыми сериализаторами.",
        "Интерактивный мастер использует ConfigurationDraft (непровалидированные значения) и тот же loader/resolver/parser.",
    ]
)

# ---------------- 8 ----------------
h("8. Провайдеры и реестр видов")
p(
    "Новый вид эксперимента подключается одним провайдером через ExperimentProviderRegistry. "
    "SQLAlchemyExperimentProvider[ConfigT] переиспользует ресурсы, инспекцию, выполнение и удаление; "
    "отдельные runtime-/command-/deletion-фабрики на вид не создаются."
)
table(
    ["Член провайдера", "Назначение"],
    [
        ["kind", "Идентификатор вида; дубликаты в реестре отклоняются"],
        ["create_config_parser()", "Парсер конфигурации вида"],
        [
            "storage_connection / owned_tables",
            "Выбор БД и полный список принадлежащих таблиц (порядок FK-safe для удаления)",
        ],
        ["assemble(...)", "Связывание планировщика и отложенного создания шагов; inspection=True для read-only"],
        ["open_components()", "Дополнительные ресурсы выполнения (например, каталог criterion)"],
        ["create_draft() / create_configuration_flow()", "Стартовый документ и интерактивный диалог (опционально)"],
    ],
)
p(
    "Провайдер объявляет таблицы; общая база создаёт только owned_tables плюс общие таблицы истории и идентичности. "
    "Дефолтный реестр built-in провайдеров образует объединённый обработчик очистки по уникальному имени эксперимента."
)

# ---------------- 9 ----------------
h("9. Планирование, шаги, обработка данных")
bullets(
    [
        "AbstractExperimentPlanner получает конфиг и читает состояние БД через абстракции persistence; результат — упорядоченный план заданий (допускает расширение зависимостями).",
        "Элемент плана = шаг + задание (Task) с метаданными диапазонов; наблюдения в план не загружаются.",
        "Шаги наследуют AbstractExperimentStep и выполняют подготовленные задания; шаг удаления получает явную область очистки.",
        "Обработка больших объёмов — reader → processor (опционально) → writer с пакетной записью; независимые задания внутри шага параллелятся при включённом parallel_workers.",
        "Отчёты — последовательно; читают сохранённые результаты вычислительных шагов, не выполняют расчётов и не подменяют данные текущим каталогом.",
    ]
)

# ---------------- 10 ----------------
h("10. Виды экспериментов")
h("10.1. Time complexity", 2)
p(
    "Сценарии связывают распределение генерации со своим набором критериев (без декартова произведения). "
    "Планировщик находит недостающие диапазоны выборок и замеров; замеры изолированы; окружение фиксируется "
    "(--environment-id или стабильное описание хоста). Reuse сохраняет выборки и замеры, overwrite удаляет данные "
    "эксперимента через TimeComplexityDeletionFacade без удаления конфигурации и регистрации."
)
h("10.2. Critical value", 2)
p(
    "Генерируются нулевые выборки; статистики вычисляются порционно через criterion и передаются нативному сервису "
    "библиотеки (PreparedStatisticDistributionResolver), повторный Монте-Карло не выполняется. Библиотека владеет "
    "источниками, квантилями и архивами; эксперимент хранит только critical_value_reference (имя, идентичность работы, "
    "ID расчёта). execute.catalog_max_statistics ограничивает целомассивную операцию библиотеки. Overwrite/delete "
    "сохраняют общий каталог и архивы."
)
h("10.3. Power", 2)
p(
    "PowerCalibrationService сначала восстанавливает зафиксированные границы эксперимента; при новой калибровке "
    "AbstractCalibrationResolver переиспользует каталог criterion или выполняет Монте-Карло с сохранением источника "
    "и кешированием границ. power_calibration хранит замороженные границы, уровень, идентичность критерия и число "
    "симуляций; power_result — биномиальные счётчики. Промежуточные статистики не сохраняются; незавершённый агрегат "
    "пересчитывается из сохранённых выборок. Несоответствующая размеру калибровка — ошибка, а не молчаливая замена."
)
h("10.4. Efficiency", 2)
p(
    "Эксперимент поддерживает вторичный анализ Hodges–Lehmann по последнему успешному power-запуску и прямую "
    "оценку Бахадура по независимо сгенерированным нулевым статистикам. EfficiencyCalculationStep и "
    "BahadurCalculationStep:"
)
bullets(
    [
        "читают кривую мощности только через power_execution_result: точные result_id и calibration_id привязаны "
        "к source_execution_id, включая переиспользованные агрегаты; чтение проверяет источник до и после выборки;",
        "численно оценивают показатель Hodges–Lehmann по кривой мощности; результат EfficiencyEstimate содержит rho, "
        "standard_error, confidence_interval, points и analytic;",
        "для Бахадура строят квантильные пороги, считают хвосты пачками через TailCountAccumulator, сохраняют "
        "efficiency_p_value и подбирают модель BIC; предварительный power-запуск не требуется;",
        "подключают цепочку AbstractAnalyticExponent: NormalLocationScaleExponent вычисляет "
        "KL(F_alternative || F_hypothesis) для нормального location-scale семейства; для остальных analytic = None.",
    ]
)
p(
    "Отчёт efficiency различает конечновыборочную оценку rho, аналитический предельный показатель и численную "
    "оценку Бахадура."
)
h("10.5. Generation only", 2)
p(
    "GenerationOnlyExperimentProvider сохраняет размеченные выборки в общей таблице generated_sample: наблюдения, "
    "фактические параметры распределения и seed каждой выборки. Параметры могут быть фиксированными или "
    "выбираться из равномерных границ отдельными случайными потоками. Критерии и отчёты не запускаются. "
    "Публичные run_generation и iter_labelled_samples используют read-only LabelledSampleReadService без "
    "создания регистрации, истории или схемы."
)

# ---------------- 11 ----------------
h("11. Хранение данных")
figure("database_schema.png", "Рис. 8. Схема БД (диаграмма из docs/diagrams репозитория).", width=15.5)
bullets(
    [
        "Доступ — через контракты DAO и SQLAlchemy; прямые sqlite3-адаптеры не используются.",
        "Выборки представлены типом Sample (pysatl_experiment.types.sample): неизменяемые наблюдения, проверки размерности/конечности; "
        "сырые массивы — только на границах с внешними библиотеками и сериализацией.",
        "experiment_execution — история запусков: имя, вид, execution_id, путь и снимок конфига, UTC-времена, статус, пути отчётов, traceback.",
        "Пользовательский реестр: ~/.pysatl-experiment/registry.sqlite (переопределяется --registry / PYSATL_EXPERIMENT_REGISTRY), "
        "ExperimentRegistrationORM связывает имя с видом, конфигом и БД; имя глобально идентифицирует эксперимент и не меняет вид при overwrite.",
        "SQLAlchemyExperimentLock — эксклюзивная транзакция SQLite через SQLAlchemy на имя эксперимента; NullPool, освобождение при завершении процесса.",
        "История сохраняется при reuse/overwrite и удаляется только при полном delete NAME.",
    ]
)

# ---------------- 12 ----------------
h("12. Отчёты")
bullets(
    [
        "JinjaReportPublisher: строгая загрузка шаблонов, потоковый рендер HTML, очистка временных файлов, публикация HTML/PDF.",
        "Встроенный шаблон — template: <имя>, пользовательский — template_path; ровно один вариант на описание отчёта; несколько отчётов на эксперимент.",
        "output_format: pdf конвертирует временный HTML в PDF, сохраняется только PDF.",
        "Артефакты NAME-REPORT_ID.html/.pdf в results_path отчёта; история хранит полные пути; файлы прошлых запусков не перезаписываются.",
        "Память: агрегаты в кортежах для повторных проходов шаблона; графики хранят кривые, не массивы наблюдений.",
    ]
)

# ---------------- 13 ----------------
h("13. Параллелизм, прогресс, логирование")
bullets(
    [
        "ProcessPoolExecutor для независимых заданий; observers в worker-процессы не передаются — обновления идут из родителя.",
        "AbstractProgressObserver.open(...) → scoped AbstractProgressScope (advance/persisted/phase); RichProgressObserver — stderr-адаптер, NullProgressObserver — по умолчанию.",
        "Уведомления о замерах и рендеринг — вне измеряемых вызовов статистик.",
        "Логирование: JSON-форматтер и Rich-консоль; настройка через --log-level/--log-file; политика ошибок — по классификации из logging/error_handling_policy.md.",
    ]
)

# ---------------- 14 ----------------
h("14. CLI и Docker")
table(
    ["Команда", "Назначение"],
    [
        ["experiment init CONFIG --type KIND", "Стартовый конфиг из ресурсов пакета"],
        ["experiment config", "Интерактивный мастер конфигурации"],
        ["experiment validate CONFIG", "Валидация без побочных эффектов"],
        ["experiment plan CONFIG", "Read-only просмотр плана (без инициализации схемы и истории)"],
        ["experiment run CONFIG", "Полный жизненный цикл (раздел 6)"],
        ["experiment register CONFIG", "Регистрация существующего конфига без запуска"],
        ["experiment list / show NAME", "Список и карточка регистрации"],
        ["experiment delete NAME", "Полное удаление с подтверждением"],
        ["experiment runs list / show / recover", "История запусков и явное восстановление прерванных статусов"],
        ["experiment catalog", "Интроспекция критериев pysatl-criterion"],
    ],
)
p(
    "Эквивалентный вход: python -m pysatl_experiment run CONFIG. Docker по умолчанию использует тот же CLI "
    "(ENTRYPOINT experiment), конфигурационная цепочка общая; относительная структура смонтированной рабочей папки сохраняется."
)

# ---------------- 15 ----------------
h("15. Расширяемость")
bullets(
    [
        "Новый вид: один SQLAlchemyExperimentProvider[YourConfig] (или AbstractExperimentProvider для другой СУБД) + регистрация в ExperimentProviderRegistry; ветвления в общий запуск не добавляются.",
        "Новые шаги и их сочетания: планировщик вида определяет состав и порядок; исполнитель универсален.",
        "Новые СУБД: контракты DAO + реализации; серверные URL поддерживаются, read-only инспекция требует доступности соединения.",
        "Новые форматы конфигурации: читатели ConfigLoader и сериализаторы ConfigDocumentWriter в CLIApplicationFactory.",
        "Новые шаблоны: Jinja-шаблоны + ресурсы пакета; компоненты отчётов получают execution_id для областей артефактов.",
        "Ограничения памяти: план — метаданные; MeasurementRepeatRangeIndex и PlanItemSequence не копируют задачи; фрагментированные чекпоинты могут давать большие планы (известное ограничение).",
    ]
)

# ---------------- 16 ----------------
h("16. Соответствие архитектуры коду")
table(
    ["Подсистема", "Путь"],
    [
        ["CLI и мастер", "src/pysatl_experiment/cli/, cli/interactive/"],
        ["Конфигурация", "configuration/, service/configuration/, types/configuration/"],
        ["Провайдеры и фабрики", "factory/, factory/provider/"],
        ["Планирование и выполнение", "service/planning/, service/execution/"],
        [
            "Виды: замеры / CV / power / efficiency / generation_only",
            "service/{measurement,critical_value,power,efficiency,generation}/, соответствующие types/",
        ],
        ["Отчёты", "service/reporting/, resources/"],
        ["Хранение", "persistence/ (db_store, models, queries, sqlalchemy)"],
        ["Реестр и блокировки", "persistence/sqlalchemy/ (registry DAO, lock)"],
        ["Выборки", "types/sample.py"],
        ["Прогресс и логирование", "service/progress/, loggers/"],
        ["Тесты", "tests/ (pytest + CI)"],
    ],
)

# ---------------- 17 ----------------
h("17. Отличия от предыдущей (legacy) архитектуры")
table(
    ["Аспект", "Legacy (дизайн-документ v1.0)", "Текущая архитектура"],
    [
        [
            "CLI",
            "create / configure / show / build-and-run",
            "run CONFIG + init/validate/plan/register/list/show/delete/config/runs/catalog",
        ],
        [
            "Конфигурация",
            "JSON в user_data/.experiments, CLI-флаги",
            "JSON/YAML-файл → RawConfig → PathResolver → Pydantic-парсер вида",
        ],
        [
            "Виды",
            "critical_value, power, time_complexity",
            "time_complexity, critical_value, power, efficiency, generation_only",
        ],
        ["Подключение вида", "Отдельные фабрики на вид", "Единый провайдер через ExperimentProviderRegistry"],
        [
            "Выполнение",
            "Фиксированный конвейер, scheduler",
            "Планировщик вида + универсальный исполнитель, reader→processor→writer",
        ],
        [
            "Идентичность",
            "Имя эксперимента",
            "Имя + пользовательский реестр + блокировки + execution_id и история запусков",
        ],
        ["Выборки", "list[float]/NDArray", "Единый неизменяемый Sample"],
        [
            "Удаление",
            "Очистка хранилищ",
            "ExperimentDeletionFacade: данные → конфиг → регистрация; каталог criterion сохраняется",
        ],
        [
            "Диаграммы",
            "PySATL Experiment final v2.drawio (old/new classes/components)",
            "design-docs/current/diagrams/ (C1, C2, жизненный цикл) + docs/diagrams/",
        ],
    ],
)

# ---------------- 18 ----------------
h("18. Тест-кейсы (подробные)")
p(
    "Каждый кейс: предусловия → шаги → ожидаемый результат → существующий автотест. "
    "Кейсы трассируются к требованиям раздела 3 и сценариям раздела 2."
)

h("18.1. Конфигурация (FR-1, UC-1…UC-3)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-01",
            "experiment init cfg.yaml --type time_complexity → открыть файл",
            "Стартовый конфиг из ресурсов пакета; файл создаётся эксклюзивно, существующий не перезаписывается",
            "tests/integration/test_configuration_examples.py",
        ],
        [
            "TC-02",
            "experiment validate на конфиге с ошибкой (неизвестное поле, пустой список уровней)",
            "Ошибка конфигурации с деталями Pydantic; каталоги, БД и отчёты не создаются",
            "tests/configuration/test_parser.py",
        ],
        [
            "TC-03",
            "Конфиг с относительными results_path и sqlite:/// URL запустить из другой рабочей папки",
            "Пути разрешены от каталога конфигурационного файла, а не от cwd",
            "tests/configuration/test_factory.py",
        ],
        [
            "TC-04",
            "experiment plan CONFIG на несуществующей БД",
            "План выведен; БД, каталоги, записи истории и резерв имени не создаются; SQLite открыт read-only",
            "tests/cli/test_run.py, tests/service/planning",
        ],
        [
            "TC-05",
            "Зарегистрировать читатель другого формата через ConfigLoader в CLIApplicationFactory",
            "CLI и интерактивный мастер используют новый формат без изменения команд",
            "tests/cli/test_configuration_extensions.py, tests/configuration/test_readers.py",
        ],
    ],
)

h("18.2. Реестр, блокировки, удаление (FR-1, FR-6, NFR-4; UC-5, UC-6)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-06",
            "experiment register CONFIG → list → show NAME",
            "Регистрация связывает имя с видом, абсолютным путём конфига и БД без запуска эксперимента",
            "tests/cli/test_management.py",
        ],
        [
            "TC-07",
            "run с именем, зарегистрированным под другим видом",
            "Запуск отклонён: вид имени менять нельзя, в том числе при overwrite",
            "tests/cli/test_run.py, tests/cli/test_management.py",
        ],
        [
            "TC-08",
            "Параллельно запустить run и delete для одного имени",
            "Вторая операция отклонена блокировкой SQLAlchemyExperimentLock; после завершения процесса блокировка освобождается",
            "tests/persistence/test_experiment_lock.py",
        ],
        [
            "TC-09",
            "experiment delete NAME с подтверждением",
            "Удалены записи эксперимента из БД, файл конфигурации и регистрация; общий каталог калибровок, другие эксперименты, "
            "отчёты и файл БД сохранены; имя доступно для нового эксперимента",
            "tests/cli/test_delete.py",
        ],
        [
            "TC-10",
            "Смоделировать сбой на середине delete",
            "Регистрация сохраняется для повторного delete; новые запуски этого имени блокируются",
            "tests/cli/test_delete.py, tests/cli/test_deletion_extensions.py",
        ],
    ],
)

h("18.3. История выполнения (FR-5, NFR-1, NFR-3; UC-8)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-11",
            "Успешный run → runs",
            "Запись running создана до runtime (execution_id до компонентов); финал — succeeded, finished_at, пути отчётов",
            "tests/service/execution/test_execution_history.py",
        ],
        [
            "TC-12",
            "run с ошибкой в шаге",
            "Статус failed + traceback; исключение содержит тот же execution_id и исходную причину",
            "tests/service/execution/test_execution_history.py",
        ],
        [
            "TC-13",
            "Принудительно завершить процесс во время run → следующий run",
            "Запись остаётся running; не помечается успешной и не удаляется; новая попытка получает новый execution_id",
            "tests/service/execution/test_execution_history.py",
        ],
        [
            "TC-14",
            "Недоступная БД истории → run",
            "Эксперимент не начинается; ошибка до создания вычислительных компонентов",
            "tests/service/execution/test_execution_history.py",
        ],
        [
            "TC-15",
            "Несколько run в режимах reuse и overwrite → runs latest / постранично",
            "Вся история сохранена; latest по времени начала; постраничная выдача стабильна; полное delete удаляет историю",
            "tests/cli/test_management.py, tests/service/execution/test_execution_history.py",
        ],
    ],
)

h("18.4. Планирование и порционная обработка (FR-3, FR-4, NFR-2; UC-7)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-16",
            "Прервать run → повторный run в reuse",
            "Планировщик находит только недостающие диапазоны выборок/замеров; завершённые чекпоинты не пересчитываются",
            "tests/service/planning/test_missing_range_planner.py, test_time_complexity_experiment_planner.py",
        ],
        [
            "TC-17",
            "run в overwrite при наличии старых результатов",
            "Шаг удаления идёт первым; последующие задания рассчитаны на пустое состояние — вычисления не пропускаются "
            "из-за результатов, которые будут удалены",
            "tests/service/planning/test_plan_snapshots.py",
        ],
        [
            "TC-18",
            "Большой объём выборок с read/write_batch_size",
            "Обработка reader→processor→writer пачками; в плане метаданные диапазонов, не наблюдения; память ограничена",
            "tests/service/batch, tests/service/planning/test_plan_snapshots.py",
        ],
    ],
)

h("18.5. Time complexity (FR-2, FR-4)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-19",
            "Конфиг с scenarios (распределение → свой набор критериев), hypothesis опущена → run",
            "Связка сценариев без декартова произведения; hypothesis по умолчанию = distribution_type; "
            "окружение зафиксировано (--environment-id или описание хоста)",
            "tests/service/planning/test_time_complexity_experiment_planner.py, tests/configuration/test_parser.py",
        ],
        [
            "TC-20",
            "overwrite time complexity",
            "Данные удалены через TimeComplexityDeletionFacade; конфигурация и регистрация сохранены",
            "tests/cli/test_run.py, tests/service/planning",
        ],
    ],
)

h("18.6. Critical value (FR-2, FR-6)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-21",
            "run critical_value → отчёт",
            "Статистики переданы нативному сервису без повторного Монте-Карло; critical_value_reference ссылается на "
            "неизменяемый расчёт; отчёт читает архив (фактический ID и count источника), а не текущий каталог",
            "tests/service/critical_value/test_critical_values.py, test_critical_value_integration.py",
        ],
        [
            "TC-22",
            "overwrite и delete после critical_value",
            "Ссылки и выборки эксперимента удалены; общий каталог и архивы библиотеки сохранены; "
            "execute.catalog_max_statistics ограничивает целомассивную операцию",
            "tests/service/critical_value, tests/cli/test_delete.py",
        ],
    ],
)

h("18.7. Power (FR-2, FR-3)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-23",
            "Повторный run power после калибровки",
            "Замороженные границы восстановлены из power_calibration; новый Монте-Карло не выполняется; "
            "агрегаты переиспользованы; статистики в БД не пишутся",
            "tests/service/power/test_power.py, test_power_integration.py",
        ],
        [
            "TC-24",
            "Калибровка несоответствующего размера; прерывание агрегата",
            "Несоответствие размера — ошибка без молчаливой замены; незавершённый агрегат пересчитан из сохранённых выборок",
            "tests/service/power/test_power.py, test_catalog.py",
        ],
    ],
)

h("18.8. Efficiency (FR-8)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-25",
            "Численная HL-оценка по кривой мощности",
            "EfficiencyEstimate содержит rho, standard_error, confidence_interval и точные использованные точки",
            "tests/service/efficiency/test_hodges_lehmann_estimator.py",
        ],
        [
            "TC-26",
            "Аналитический показатель: идентичные распределения; сдвиг среднего d; масштаб v; неподдерживаемое семейство",
            "KL = 0; d²/2σ²; 0.5·(v−1−ln v); supports()=False → analytic=None",
            "tests/service/efficiency/test_analytic_exponent.py",
        ],
        [
            "TC-27",
            "EfficiencyCalculationStep на поддерживаемой и неподдерживаемой паре; чтение старых записей",
            "Analytic прикреплён при поддержке, иначе None; JSON-payload без миграции; старые строки читаются с analytic=None",
            "tests/service/efficiency/test_efficiency_calculation_step.py",
        ],
        [
            "TC-28",
            "experiment run для efficiency-конфига",
            "Планировщик разрешил hypothesis/distribution из снимка конфигурации исходного power-запуска; "
            "отчёт печатает аналитический показатель с оговоркой о предельном характере",
            "tests/cli/test_efficiency.py",
        ],
    ],
)

h("18.9. Отчёты и интеграция (FR-7, UC-11)", 2)
table(
    ["ID", "Шаги", "Ожидаемый результат", "Автотест"],
    [
        [
            "TC-29",
            "Два запуска с одинаковым шаблоном; output_format: pdf",
            "Артефакты NAME-REPORT_ID не перезаписывают файлы прошлых запусков; пути в истории; сохраняется только PDF",
            "tests/service/reporting/test_reports.py, test_persisted_reports.py",
        ],
        [
            "TC-30",
            "Запуск примеров; собственный провайдер; PostgreSQL",
            "Примеры конфигов из experiment_example выполняются; custom-вид подключается одним провайдером без ветвлений; "
            "жизненный цикл работает на серверной СУБД",
            "tests/integration/test_configuration_examples.py, test_custom_experiment_example.py, test_postgresql_lifecycle.py",
        ],
    ],
)

# ---------------- 19 ----------------
h("19. Приложение: артефакты")
bullets(
    [
        "Диаграммы (одним файлом): design-docs/current/diagrams/PySATL-experiment_architecture.drawio — C1/C2, "
        "run_lifecycle, C3/C4, полная c4_all_classes и отдельные c4_classes_* для каждого пакета; "
        "experiment_architecture и database_schema встроены как SVG-изображения из docs/diagrams.",
        "Полный проверяемый список классов: design-docs/current/diagrams/class_inventory.md. Генераторы "
        "generate_diagrams.py и class_diagrams.py заново обходят AST всех модулей, включая вложенные классы.",
        "Диаграммы из репозитория: experiment_architecture.(png|svg), database_schema.(png|svg) — копии из docs/diagrams (main @ 2ed1762).",
        "Пользовательская документация: docs/architecture.md, docs/cli.md, docs/configuration.md, docs/criterion_caching.md, docs/custom_experiment.md.",
        "Legacy-материалы: design-docs/legacy/ (дизайн-документ v1.0 RU/EN, drawio old/new, отчёт о сверке от 17.10.2026).",
        "Релизная линия: main @ 2ed1762 и CHANGELOG.md для v1.0.0.",
    ]
)

doc.save(OUT)
print("saved:", OUT)
