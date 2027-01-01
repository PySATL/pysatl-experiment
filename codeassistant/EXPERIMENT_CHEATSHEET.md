# Памятка запуска PySATL Experiment

Проверено по `README.md`, `docs/cli.md`, `docs/configuration.md`, `docs/experiments.md` и `docs/docker.md` для `main @ 2ed1762`.

## 1. Требования и установка

- Python **3.10–3.12**.
- `pysatl-criterion>=2.0.0,<3.0.0`; в lock-файле закреплена версия 2.0.0.
- SQLite работает в основной установке. Для PostgreSQL нужен extra `postgres`.
- Для `v1.0.0` используйте **новую БД или новую PostgreSQL-схему**. Alembic revision `0001_initial` предназначен только для нового хранилища; БД предрелизных сборок не мигрируются.

Установка из PyPI:

```bash
python -m pip install pysatl-experiment
experiment --version
```

С PostgreSQL:

```bash
python -m pip install "pysatl-experiment[postgres]"
```

Из исходников (проверенная версия Poetry — 2.4.1):

```bash
poetry install --only main
poetry run experiment --help
```

Для разработки:

```bash
poetry install --with dev
poetry run pytest
```

Ниже используется команда `experiment`. В checkout добавляйте перед ней `poetry run`. Эквивалентный вход: `python -m pysatl_experiment`.

## 2. Самый короткий запуск

```bash
experiment init user_data/critical.yaml --type critical_value
experiment validate user_data/critical.yaml
experiment plan user_data/critical.yaml
experiment run user_data/critical.yaml --json
experiment runs list critical
```

Имя по умолчанию — имя файла без расширения (`critical`). Задать другое можно при создании: `--name NAME`.

Стартер создаёт 1 000 выборок для каждого размера 16, 32 и 64. Перед массовым запуском проверьте `generate.samples_count`, `generate.sample_sizes`, критерии и отчёты. Для небольшой проверки уменьшите эти значения в YAML; у power также согласуйте `execute.calibration_min_samples` с доступной калибровкой.

Результаты стартера:

- конфигурация: `user_data/critical.yaml`;
- БД: `user_data/data/experiments.sqlite`;
- HTML-отчёт: `user_data/reports/`;
- история: команда `experiment runs list critical`.

**Относительные пути внутри конфигурации считаются от каталога конфигурационного файла, а не от текущей рабочей папки.**

## 3. Изолированный реестр

По умолчанию реестр: `~/.pysatl-experiment/registry.sqlite`. Для отдельной рабочей области задавайте `--registry` **до команды** и используйте один путь во всех операциях:

```bash
experiment --registry user_data/registry.sqlite run user_data/critical.yaml --json
experiment --registry user_data/registry.sqlite runs list critical
```

Альтернатива: переменная `PYSATL_EXPERIMENT_REGISTRY`.

`validate` и `plan` не создают БД, отчёты, регистрацию и историю. `plan` разрешает компоненты и читает существующие checkpoints. `run` автоматически регистрирует имя и создаёт новый `execution_id` при каждом принятом запуске.

## 4. Пять видов экспериментов

Создание стартовых конфигураций:

```bash
experiment init user_data/critical.yaml --type critical_value
experiment init user_data/power.yaml --type power
experiment init user_data/efficiency.yaml --type efficiency
experiment init user_data/timing.yaml --type time_complexity
experiment init user_data/samples.yaml --type generation_only
```

| Вид | Назначение | Важная зависимость |
| --- | --- | --- |
| `critical_value` | Критические границы по нулевым выборкам | Может подготовить общую калибровку для power |
| `power` | Доля отклонений H₀ на альтернативе | Нужна совместимая калибровка; при отсутствии создаётся Monte Carlo |
| `efficiency` | Hodges–Lehmann по power или прямой Bahadur | Для HL нужен успешный power-запуск и минимум три подходящих размера |
| `time_complexity` | Время вычисления статистики | Измерения последовательные: `concurrent_measurements: 1` |
| `generation_only` | Маркированные выборки | Отчёты не требуются |

## 5. Связанный сценарий critical value → power → efficiency

Готовые документированные примеры используют общую БД и должны запускаться в этом порядке:

```bash
experiment run experiment_example/configs/critical_values/normal_critical_value.yaml --json
experiment run experiment_example/configs/power/normal_power.yaml --json
experiment run experiment_example/configs/efficiency/normal_control_efficiency.yaml --json
```

Здесь efficiency читает сценарий `normal_control` эксперимента `normal_power`. При переносе настроек в собственные файлы сохраните совместимыми:

- семейство H₀, критерий и его параметры;
- размеры и число калибровочных выборок;
- уровень значимости;
- `storage_connection`, `power_experiment`, `scenario`, `significance_levels`.

Для Hodges–Lehmann после фильтра `min_power` должно остаться **не меньше трёх различных размеров выборки**. Для демонстрации полной кривой в примере установлено `min_power: 0`.

Прямой Bahadur не требует power-запуска, но `experiment_example/configs/efficiency/bahadur_demo.json` — тяжёлый пример: 480 000 вычислений статистики H₀ при первом полном запуске.

Независимые примеры:

```bash
experiment run experiment_example/configs/time_complexity/normal_time_complexity.yaml --json
experiment run experiment_example/configs/generation_only/normal_generation_only.yaml --json
```

## 6. Reuse, overwrite и повтор после ошибки

Режим задаётся в конфигурации:

```yaml
run_mode: reuse
```

- `reuse`: использовать совместимые checkpoints и выполнить недостающую работу. Отдельной команды `resume` нет — после ошибки повторите `run CONFIG`.
- `overwrite`: удалить принадлежащие эксперименту вычислительные данные и пересчитать. Конфигурация, регистрация и история сохраняются.
- План overwrite сначала содержит `delete`; последующие шаги планируются для ожидаемого пустого состояния. Сам `plan` ничего не удаляет.
- Для power после сбоя overwrite сначала успешно завершите новый power в `reuse`, затем запускайте зависимый efficiency.

Для timing при смене измерительной среды используйте один осмысленный идентификатор:

```bash
experiment plan user_data/timing.yaml --environment-id laptop-baseline
experiment run user_data/timing.yaml --environment-id laptop-baseline
```

## 7. История, восстановление конфигурации и recovery

```bash
experiment runs list critical --json
experiment runs show critical EXECUTION_ID --json
experiment config export critical --execution EXECUTION_ID --output recovered.yaml
experiment validate recovered.yaml
```

`EXECUTION_ID` возвращается `run --json`. Экспорт не перезаписывает существующий файл и сохраняет исходные абсолютные пути; проверьте их перед повторным использованием.

После аварийного завершения процесса:

```bash
experiment runs list critical
experiment runs recover critical --json
```

Recovery только помечает подтверждённо прерванные запуски как failed; вычисления не перезапускаются. Нужны исходный реестр и общий каталог блокировок.

## 8. Реестр и удаление

```bash
experiment register user_data/critical.yaml
experiment list
experiment show critical
experiment delete critical
```

`delete` требует интерактивного подтверждения; обходного `--yes` нет. Удаляются записи эксперимента, его конфигурация и регистрация. Сохраняются файл БД, другие эксперименты, общие калибровки и отчёты.

## 9. Docker Compose

Из корня checkout:

```bash
mkdir -p user_data
export PYSATL_EXPERIMENT_IMAGE=pysatl-experiment:local
docker compose build pysatl-experiment
docker compose run --rm pysatl-experiment init user_data/critical.yaml --type critical_value
docker compose run --rm pysatl-experiment validate user_data/critical.yaml
docker compose run --rm pysatl-experiment plan user_data/critical.yaml
docker compose run --rm pysatl-experiment run user_data/critical.yaml --json
docker compose run --rm pysatl-experiment runs list critical
```

На Windows PowerShell вместо `export` и `mkdir -p`:

```powershell
New-Item -ItemType Directory -Force user_data
$env:PYSATL_EXPERIMENT_IMAGE = "pysatl-experiment:local"
```

`user_data/` монтируется в `/app/user_data`; там сохраняются конфигурация, реестр, БД и отчёты. Каталог должен быть доступен контейнерному пользователю на запись. Не меняйте путь монтирования между запусками: регистрация и история хранят абсолютные контейнерные пути.

Полный Docker smoke:

```bash
bash scripts/smoke_docker.sh pysatl-experiment:local
```

## 10. Полезные справочные команды

```bash
experiment catalog types
experiment catalog generators
experiment catalog criteria --hypothesis normal
experiment catalog templates
experiment config show user_data/critical.yaml
experiment --log-level INFO --log-file user_data/critical.log run user_data/critical.yaml
```

Глобальные опции (`--registry`, `--log-level`, `--log-file`) ставятся до имени команды. JSON пишется в stdout; прогресс и диагностика — в stderr.
