# Review PR #176 «Feature/refactor» (alex98247)

Дата: 2026-12-15. Ветка локально: `pr-176` ← `origin/feature/refactor`.
Масштаб: 669 файлов, +28 382/−31 078. **Breaking change**: старый CLI и схемы конфигов удалены.

## Вердикт

Архитектурно — сильная работа, соответствует AGENTS.md. **Перед merge обязательно**: починить mypy, version/TODO, решить вопрос Windows-совместимости lock-путей; желательно — janitor зависших run и порт логирования.

## Проверки (локально, .venv, pysatl-criterion 1.1.0.dev58 из testpypi)

| Проверка | Результат |
|---|---|
| `ruff check` / `ruff format --check` | ✅ чисто (411 файлов) |
| `mypy src/pysatl_experiment` (как в CI) | ❌ 1 ошибка: `service/measurement/process_measurement_session.py:91` — `PipeConnection[Any, Any]` vs `Connection[Any, Any]` |
| Полный pytest (646 тестов) | 631 passed / 15 failed / 5 skipped → после `pip install -e .` все 15 разобраны, **ни одного подтверждённого бага логики PR** |
| E2E примеров конфигов (`tests/integration/test_configuration_examples.py`) после `pip install -e .` | ✅ 9/9 passed (174 c) — первый «фейл» был из-за установленной в venv старой main, артефакт окружения |

### Итоговая классификация 15 падений (все учтены)
- 9 — E2E: в venv стояла старая main → после установки кода PR все зелёные.
- 3 — `tests/configuration/test_readers.py` (BOM): тест пишет `\ufeff` без `encoding="utf-8"`; на локали Windows cp1251 падает, на UTF-8 CI проходит. Портативность теста, не баг продукта.
- 1 — `test_registry_initializes_only_its_own_table_and_reads_escaped_paths`: lock-каталог `.registry ? # %.sqlite.locks` содержит символы, запрещённые в Windows (`?#%`). CI на Ubuntu — **реальная кроссплатформенная проблема**: пользователям на Windows продукт сломается.
- 1 — `test_abrupt_process_exit_leaves_a_committed_running_attempt`: дочерний процесс уперся в 15-с таймаут (медленный spawn/импорт на Windows). Проверить на CI.
- 1 — PDF-отчёт (3 страницы вместо 2): локальные зависимости расходятся с `poetry.lock` PR (matplotlib 3.11.2 vs 3.10.9, pypdf 6.19 vs 7.1.1, weasyprint не установлен) → **проверить на CI с lock**.

### Зависания на Windows (проверено покаталогово, 2026-12-15)
Все три — многопроцессные тесты с `workers=2` (multiprocessing spawn), стабильно воспроизводятся, вешают весь прогон:
- `tests/service/critical_value/test_critical_value_integration.py::test_full_run_reuse_gap_levels_and_overwrite[2]`
- `tests/service/power/test_power_integration.py::test_power_counts_pdf_reuse_recovery_and_overwrite[2]` (вариант `[1]` проходит)
- `tests/service/measurement` — зависание после 9 тестов

В первом полном прогоне эти тесты прошли (734 c) — зависание флаковое, но устойчиво повторяется при повторных запусках. CI этого не видит (Ubuntu). Рекомендация: либо чинить spawn-пайплайн на Windows, либо заявить Windows неподдерживаемой и пропускать эти тесты на win32.

### Покаталоговый счёт (пакеты, не охваченные первым полным прогоном)
cli 79 ✅ (167 c) · configuration 73 ✅ / 3 ❌(BOM) · factory 3 ✅ · parallel 50 ✅ · persistence 70 ✅ / 2 ❌ · types 30 ✅ · service: batch 56 ✅, criterion 35 ✅, critical_value 13 ✅ (+integration: 9 ✅, [2] — hang), efficiency 2 ✅, execution 17 ✅, generation 56 ✅, measurement — hang, planning 33 ✅, power 22+35 ✅ (integration [1] ✅, [2] — hang), progress 7 ✅, reporting 12 ✅ / 1 ❌(PDF)

## Сильные стороны

1. **Провайдер-реестр** (`ExperimentProviderRegistry`): виды экспериментов регистрируются один раз, команды/deletion/интерактивные флоу собираются без ветвлений по типам. Соответствует требованию расширяемости AGENTS.md.
2. **Жизненный цикл запусков** (`ConfiguredExperimentRunner`): история (`running→succeeded/failed` + traceback + снимок конфига) пишется отдельной транзакцией, `open_history` доступен вне runtime; результат фиксируется независимо от вычислений.
3. **Блокировки**: отдельный SQLite-файл на эксперимент, `BEGIN EXCLUSIVE`, `NullPool` — корректное владение при смерти процесса; защита от `fakeowner`-ФС (SMB/Docker Desktop).
4. **Efficiency-эксперимент**: Hodges–Lehmann через взвешенный МНК по `log(1−power)`, отсев вырожденных точек, ДИ 95%, HTML+PDF отчёты; читает чужие power-результаты из той же БД.
5. **CI**: matrix 3.10–3.12, random-order, E2E примеров на 3.11, отдельный PostgreSQL lifecycle job, `docker.yaml`, ruff+mypy+pytest.
6. **Документация**: +2.6k строк (cli.md, configuration.md, custom_experiment.md, experiments.md, architecture.md), AGENTS.md в репозитории.
7. Планировщики per-kind (time complexity 225 строк — самый сложный, power/critical/efficiency компактные), чёткое разделение planning/execution/persistence.

## Замечания (по убыванию важности)

1. **mypy падает** (см. таблицу проверок). Автор заявляет «Ruff passed», mypy не упомянут — но CI его гоняет. Фикс аннотации обязателен.
2. `pyproject.toml: version = "0.3.0"  # TODO: proper version!!` — прямой контр-пример issue #156; перед релизом 1.0.0 нужен нормальный versionning (проект раньше использовал dynamic-versioning).
3. **Windows: lock-каталоги с недопустимыми символами + флаковые зависания multiprocessing-тестов** (см. классификацию и раздел зависаний). Три интеграционных теста с `workers=2` стабильно вешают прогон на Windows. Нужны нормализация имён lock-путей (хеш) и починка/пропуск spawn-тестов на win32, либо явно заявленная неподдержка Windows.
4. Зависшие `running`-записи после аварийного завершения процесса не очищаются — issue #154 (janitor) в новой архитектуре остаётся открытым.
5. Логирование — базовый stdlib (`cli.py: _configure_logging`): без структурного контекста, без проброса логов worker-процессов. Ваши PR #149/#152 в #176 не входят (`git cherry`) — портировать после merge.
6. Миграций БД нет: старые пользовательские БД (`user_data/pysatl.sqlite`) просто не поднимутся; `SQLAlchemySchemaManager` создаёт только недостающие таблицы. Согласовано с политикой «старые конфиги не поддерживаются», но стоит валидировать схему с понятной ошибкой.
7. `SQLAlchemyExperimentLock`: движок SQLite создаётся на каждый `acquire` (лишний оверхед при частых lock/unlock); проверка `/proc/mounts` — только Linux, на Windows/mac молча пропускается.
8. Локальный мусор: `src/pysatl_experiment/cli/commands/__pycache__` присутствует только в рабочем дереве (не закоммичен) — к самому PR отношения не имеет, стоит просто удалить у себя.
9. PR body: «Solve the issue: #___» — не заполнено; связывание с issues (закрытие #153/#157 и др.) не оформлено.

> **Поправка (2026-12-16)**: ранее здесь был пункт про «мёртвые модули с битыми импортами» (`cli/validation/`, `configuration/experiment_config/`, `build_and_run.py`, `experiment_storage.py`). Проверка по свежему `origin/feature/refactor` показала: этих файлов **в ветке #176 нет** — они появились из-за черри-пиков старых коммитов в ветку #177 и уже удалены там (коммит `6a2d93e`). Замечание с Лёши снято.

## Что это меняет для открытых issues

- Вероятно закрываются #176-кодом: #157 (docker), #153 (частично — статусы есть, janitor нет), #125 (частично — `experiment init` + wizard), #109/#72/#70 (переписанный CLI/отчёты) — требуют ручной перепроверки и закрытия.
- Не затронуты и остаются актуальными для новой архитектуры: #154, #155, #165, #169–172, #136, #143, #156 (TODO в version!), #161–167 (часть формулировок описывает удалённую структуру — переформулировать).
