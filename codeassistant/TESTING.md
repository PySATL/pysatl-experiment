# Тестирование PySATL Experiment

Состояние и план относятся к `main @ 2ed1762` и локальным исправлениям из этого аудита. Процент покрытия — это индикатор непроверенных ветвей, а не доказательство отсутствия ошибок.

## 1. Что уже проверено

- Текущее дерево содержит **1 022 собранных теста** (`pytest --collect-only -q tests`).
- Большой сквозной smoke добавлен в `tests/integration/test_full_smoke.py`.
- Он запускает настоящий `experiment` в отдельных CLI-процессах, с изолированными реестром и рабочими каталогами, без чтения состояния пользователя.
- Сценарий проверяет все пять видов: `critical_value`, `power`, `efficiency`, `time_complexity`, `generation_only`.
- Проверяются `validate` и read-only `plan`, запуски, история, HTML/PDF-сигнатуры, записи БД, связанная цепочка critical value → power → efficiency, reuse с теми же `result_id`, overwrite timing, экспорт конфигурации и подтверждённое удаление generation-only.
- Повторный запуск после синхронизации зависимостей: **1 passed за 404,21 с**.
- Регрессионный набор исправленных Windows-сценариев: **33 passed**.

Запуск большого smoke:

```bash
poetry run pytest tests/integration/test_full_smoke.py -q
```

Он занимает несколько минут: это намеренно полный экспериментный сценарий, а не быстрый unit-тест. Таймаут каждого отдельного CLI-вызова — 180 секунд.

## 2. Измерение покрытия

Базовый прогон без integration до текущего аудита дал **9 486 statements, 471 missed, 95,0% statements**. Тогда было собрано 947 тестов: 942 прошли, 5 падений исправлены; повторный targeted-набор дал 30 passed. Эти 95,0% — базовая точка для плана, а не окончательный результат повторного прогона.

`.coveragerc` исключает тесты и `src/pysatl_experiment/__main__.py`. По умолчанию branches не учитывались. Поэтому для цели 100% нужно измерять оба показателя и отдельно закрыть вход `__main__.py`.

Адресный повторный coverage-прогон новых тестов не дал достоверной метрики: в текущем Windows-окружении pytest-cov/coverage вызывает `ImportError: cannot load module more than once per process` при загрузке NumPy. Смена coverage core проблему не устранила. Поэтому базовые **95,0% statements** не переоценивались; общий и branch coverage по-прежнему нужно проверить в CI.

Полная локальная команда с branch coverage:

```bash
poetry run pytest tests --ignore=tests/integration \
  --cov=src/pysatl_experiment --cov-config=.coveragerc --cov-branch \
  --cov-report=term-missing --cov-report=xml:coverage.xml \
  --cov-report=html:htmlcov
```

Полный набор, включая integration:

```bash
poetry run pytest --random-order tests
```

PostgreSQL требует `PYSATL_TEST_POSTGRES_URL`; иначе PostgreSQL-специфичные проверки не считаются пройденными. Docker smoke — отдельный обязательный релизный gate, а не замена pytest.

## 3. Какие бывают тесты и что подходит проекту

| Вид | Назначение | Применение в PySATL Experiment |
| --- | --- | --- |
| Unit | Одна функция/класс, быстрые граничные случаи | `Sample`, identity, planners, readers, estimators |
| Contract | Одинаковый контракт разных реализаций | DAO SQLite/PostgreSQL, config readers, report publishers |
| Integration | Несколько компонентов и реальное хранилище | SQLAlchemy, миграции, history, reuse/rollback |
| End-to-end | Пользовательский сценарий целиком | CLI critical → power → efficiency |
| Smoke | Быстро ответить, работает ли основной путь | Текущий полный smoke, clean wheel и Docker smoke |
| Regression | Зафиксировать уже найденный дефект | Windows-пути/BOM/tempfiles, точные power bindings |
| Parametric | Один сценарий для многих входов | Все виды, размеры, форматы, tail direction |
| Property-based | Свойства для большого набора сгенерированных входов | `Sample`, cursor codec, диапазоны checkpoints |
| Metamorphic | Связь результатов при контролируемом изменении входа | Смена batch size не меняет данные и identity |
| Concurrency | Гонки, блокировки, атомарность | Два run/delete, конкурентные power writes |
| Fault injection | Сбой БД, процесса, writer/report | Rollback, failed history, recovery, повторный reuse |
| Migration/schema | Новая БД и несовместимое старое хранилище | Alembic `0001_initial`, явный rejection prerelease DB |
| Compatibility | Матрица окружений | Python 3.10–3.12, Windows/Linux, SQLite/PostgreSQL |
| Performance/memory | Время и ограниченная память | Порционные читатели, большие диапазоны без полного RAM |
| Packaging | Проверка поставляемого артефакта | Wheel resources, clean install, PDF, версии |
| Security | Секреты, небезопасные пути и входы | Redaction DSN/паролей, malformed YAML/cursor |
| Fuzz | Случайные/повреждённые входы | JSON/YAML, DSN, base64 cursor, serialized identity |
| Mutation | Проверка силы assertions | Маленькие дефекты должны ломать хотя бы один тест |

100% statements не означает 100% branches, а оба вместе не означают корректность статистики. Для статистических формул нужны эталонные значения и независимые оракулы, а не только выполнение строк.

## 4. Рекомендуемый новый класс тестов

### Property-based + metamorphic

`hypothesis` и `mutmut` добавлены в test-зависимости. Реализован первый набор детерминированных проверок:

- `tests/types/test_sample_properties.py`: владение исходным массивом, сохранение значений и read-only представление `Sample`;
- `tests/persistence/sqlalchemy/test_sample_cursor_properties.py`: round-trip, канонический payload, URL-safe base64, строгая валидация, привязка query/operation и каждого измерения ключа, fuzz повреждённых входов;
- `tests/service/planning/test_missing_range_properties.py`: сравнение пробелов с математическим дополнением и неизменность результата при смене window/page size;
- `tests/service/measurement/test_perf_counter_statistic_timer.py`: одиночные и повторные вызовы, фейковые часы, невалидные `calls_count`, исключение статистики;
- `tests/service/generation/test_public_generation_api.py`: `run_generation`, `iter_labelled_samples` и compatibility import общего reader.

Пять новых файлов: **34 passed**, в том числе отдельный запуск с `--random-order`. Вместе с исходными тестами `Sample`, cursor/DAO, planner и generation reader: **75 passed**. Ruff, mypy и `ruff format --check` для пяти файлов прошли без ошибок.

Воспроизведение полного адресного набора:

```bash
.venv/Scripts/python.exe -m pytest -q \
  tests/types/test_sample_properties.py \
  tests/types/test_sample.py \
  tests/persistence/sqlalchemy/test_sample_cursor_properties.py \
  tests/persistence/sqlalchemy/test_generated_sample_dao.py \
  tests/service/planning/test_missing_range_properties.py \
  tests/service/planning/test_missing_range_planner.py \
  tests/service/measurement/test_perf_counter_statistic_timer.py \
  tests/service/generation/test_public_generation_api.py \
  tests/service/generation/test_generated_sample_reader.py
```

В CI используй `poetry run pytest` с тем же списком файлов.

Следующие кандидаты:

1. **Batch-size metamorphic test**: один seed и конфигурация, разные `read_batch_size`/`write_batch_size`; серии выборок, identity, checkpoint ranges и вычисленные результаты совпадают.
2. **Reuse metamorphic test**: повторный run меняет `execution_id` и историю, но не меняет переиспользованные `result_id`/`calibration_id` и не дублирует выборки.
3. **Redaction property test**: пароли и известные credential-параметры не появляются в registry, snapshot, `config show` и export при произвольных безопасных значениях остальных полей.

### Mutation testing

После достижения высокого statement/branch coverage подключить `mutmut` или `cosmic-ray` к небольшим наборам:

- `calibration_identity.py`, `sample_cursor_codec.py`, `missing_range_planner.py`;
- `power_execution_result` и power binding/rollback;
- `ExperimentExecutionDAO`, recovery и блокировки;
- path resolution и credential redaction.

Смотреть не только killed mutants, но и выжившие эквивалентные мутанты. Каждый содержательный выживший мутант — кандидат на новый regression/property-тест. Не ставить mutation-прогон в каждый PR целиком: сначала nightly или изменённые модули.

Первый модульный gate настроен для `sample_cursor_codec.py`; тестовый набор включает property-тесты курсора и DAO:

```bash
.venv/Scripts/mutmut.exe run --max-children 1
.venv/Scripts/mutmut.exe results
```

Полный локальный прогон после усиления assertions: **73/73 killed, 0 survived, 0 not checked, 0 timeout**, длительность **683,25 с** (около 11 минут). Пустой вывод `mutmut results` подтверждает отсутствие необработанных статусов. Это результат только для `sample_cursor_codec.py`, а не mutation score всего проекта.

В CI команду следует заменить на `poetry run mutmut ...`. Каталог `mutants/` исключён из pytest и Git.

## 5. План до 100% statements и branches

### Этап 1. Сделать метрику честной

- Включить `branch = true` в конфигурацию coverage.
- Убрать исключение `__main__.py`; тесты по-прежнему не входят в измеряемый production-код.
- Публиковать XML/HTML и сводку statements + branches для Python 3.12.
- Хранить baseline по непокрытым строкам и ветвям; не добавлять `# pragma: no cover` ради процента.
- После закрытия пробелов установить `--cov-fail-under=100`; до этого не выдавать промежуточный процент за завершённую цель.

### Этап 2. Закрыть нулевые и самые низкие зоны

По базовому отчёту:

- Закрыты новыми тестами: `generation/__init__.py`, `generation/iter_labelled_samples.py`, `generation/run_generation.py`, compatibility import `service/statistics/generated_sample_reader.py` и основные ветви `perf_counter_statistic_timer.py`.
- Остаётся `sql_alchemy_execution_recovery_dao.py` (36,2% в старом baseline): нет владельца, живой/умерший PID, чужой lock scope, повторный recovery, ошибки БД. Это отдельный recovery/process-набор, в текущую быструю итерацию он не входил.

### Этап 3. CLI и интерактивный мастер

- `history_commands.py` (72,1%): list/show/recover, pagination, пустая история, failed/running, JSON и человекочитаемый вывод, ошибки registry;
- `significance_execution_editor.py` (72,7%), `questionary_wizard_ui.py` (75,7%), `time_complexity_configuration_flow.py` (83,3%): отмена, повторный ввод, невалидные значения, пустые списки, выход без сохранения;
- остальные CLI output/registry/configuration flows: все early returns, ошибки записи и отказ от перезаписи.

UI тестировать через заменяемый интерфейс/fake, а не реальным интерактивным вводом в CI.

### Этап 4. Измерения и конкурентность

- `process_measurement_session.py` (78,9%): исключение worker, timeout, повторное использование, завершение процесса, восстановление после failed session;
- `time_complexity_measurement_step.py` (87,0%): partial checkpoints, reuse, overwrite, environment mismatch, пустые диапазоны;
- lock/recovery: конкурентные run/delete, устаревший lease, чужой эксперимент, сбой освобождения;
- power writes: обе СУБД, уникальные ограничения, откат prefix rows, повторная запись и конфликт содержимого.

Timing-тесты не должны полагаться на абсолютную скорость машины; проверять вызовы, порядок, диапазоны и устойчивость к фейковым часам.

### Этап 5. Предметная логика и хранение

По XML отчёту пройти каждый файл с missed lines, начиная с больших чисел:

- power result DAO/calculation/calibration/binding и `PowerTask`;
- reporting, особенно `time_complexity_report_step.py`, ошибки шаблонов и PDF;
- registry/config path/DSN redaction;
- identity/result models, enum validators и abstract methods;
- efficiency HL/Bahadur: недостаток точек, неподдерживаемые семейства, NaN/Inf, rollback;
- миграция `0001_initial` и rejection существующего несовместимого хранилища.

Для каждой ветки `if`/`except` нужен хотя бы один вход, который её реально выбирает. Для `match`/enum — все варианты и неизвестное значение. Для DAO — успех, пустой результат, конфликт и rollback.

### Этап 6. Внешние и комбинированные проверки

- Прогнать весь набор на Python 3.10, 3.11 и 3.12.
- Прогнать PostgreSQL integration в service container; локальный skip не засчитывать как покрытие.
- Прогнать clean wheel и Docker smoke; для subprocess coverage при необходимости включить `coverage.process_startup` и объединять данные через `coverage combine`.
- Отдельно учитывать Windows-специфичные пути; объединять coverage ОС только после проверки соответствия исходников.
- Добавить nightly property/fuzz и модульный mutation-прогон.

### Этап 7. Приёмка 100%

Цель считается достигнутой только когда одновременно:

1. statements = 100% и branches = 100% для всего `src/pysatl_experiment`, включая `__main__.py`;
2. полный pytest зелёный на всех поддерживаемых Python;
3. PostgreSQL, clean wheel и Docker gates зелёные;
4. нет новых исключений строк/ветвей без письменного обоснования;
5. для статистических формул есть эталонные оракулы, а для критичной логики — regression/property-тесты.
