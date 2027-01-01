# Release readiness PySATL Experiment

Дата проверки: 30.12.2026. База: `main == origin/main == 2ed1762bec408ae46ca1682e88bb94c2d704fd7c`.

## Короткий вердикт

**`v1.0.0` уже выпущен и опубликован.** Повторно выпускать эту версию не нужно. GitHub Release существует, PyPI содержит wheel и sdist `1.0.0`, Docker Hub содержит `v1.0.0` и `latest` с одинаковым digest.

Тег `v1.0.0` указывает на `80e6ae0f011c911394952e3f602eb50c25607916`. Между тегом и текущим `main` изменились только `.github/workflows/ci.yaml` и `docs/docker.md`; исходный код пакета совпадает.

**Для следующего релиза текущее состояние — conditional no-go.** Сначала нужно разобраться с незакоммиченными локальными изменениями, повторить полный CI уже с новым smoke и восстановить текущий Docker Hub login check. Он падает с `unauthorized: incorrect username or password`.

Никакие коммиты, теги, публикации или внешние release-операции в ходе аудита не выполнялись. Fetch публичного тега и загрузка опубликованных артефактов для проверки не являются публикацией.

## Подтверждённое состояние опубликованного v1.0.0

- GitHub Release `v1.0.0` опубликован 30.12.2026 в 12:07:11 UTC.
- Release-job **Publish to PyPI** на коммите тега успешно завершён 30.12.2026 в 12:51:48 UTC: [run 52746604384](https://github.com/PySATL/pysatl-experiment/actions/runs/52746604384/job/163276804066).
- Release-job **Publish the tested image to Docker Hub** успешно завершён в 12:52:34 UTC: [run 52746604384](https://github.com/PySATL/pysatl-experiment/actions/runs/52746604384/job/163277063216).
- [PyPI 1.0.0](https://pypi.org/pypi/pysatl-experiment/1.0.0/json) содержит не-yanked wheel и sdist, загруженные в 12:51 UTC.
- [Docker Hub tags](https://hub.docker.com/v2/namespaces/pysatl/repositories/pysatl-experiment/tags?page_size=100): `v1.0.0` и `latest` указывают на `sha256:43c9b84ade44cfe5275b9710f5b4460b47fdc4f7e755ef716e60c2cc4dd15b65`.
- Загруженные опубликованные wheel/sdist прошли локальную проверку имени, версии, Python `>=3.10,<3.13`, десяти упакованных resource-файлов и лицензии.
- Все **420 файлов** Python-кода и ресурсов опубликованного wheel побайтово совпали с исходниками тега `v1.0.0`; пропущенных, лишних и изменённых файлов нет.
- SHA-256 скачанных файлов совпали с PyPI: wheel `e3d27cc57d45dc8ba993b973037af4fe7a41960a02a5ccd9755a60ab788448e6`, sdist `092aee99c4b09921f9a6c2dc3c5a0183fc93b14b3c32519c2ccb8279e8dcc88e`.

## Локальные проверки текущего main и рабочего дерева

| Проверка | Результат |
| --- | --- |
| Обновление `main` | `2ed1762`, совпадает с `origin/main` |
| Версии окружения против `poetry.lock` | 0 релевантных расхождений |
| `pip check` | Passed |
| Ruff format/check | Passed; 529 файлов в расширенной проверке, включая генераторы диаграмм |
| mypy `src tests` | Passed, 527 файлов |
| `mkdocs build --strict` | Passed |
| `poetry check --lock` | Passed |
| Сбор тестов | **1 022 tests collected** |
| Полный большой smoke | **1 passed за 404,21 с** |
| Windows regression-набор | **33 passed** |
| Небольшой integration-набор | **25 passed, 10 skipped**; все skips требуют `PYSATL_TEST_POSTGRES_URL` |
| Custom provider + execution recovery | **10 passed, 1 skipped**; skip требует PostgreSQL |
| Power writes/bindings SQLite | **6 passed, 6 PostgreSQL-вариантов deselected**; включая reuse/rollback/overwrite |
| Диаграммы | 336 классов, 19 листов в существующем `PySATL-experiment_architecture.drawio` |
| DOCX RU/EN | Обе прошли XSD + semantic validation; визуально 25/18 страниц, 0 content-loss, 0 clipped/near-blank |
| `poetry build` | Wheel и sdist `0.1.0.dev361` собраны |
| Метаданные и ресурсы dev wheel/sdist | Passed |
| Метаданные и ресурсы опубликованных 1.0.0 wheel/sdist | Passed |
| Полный non-integration coverage | Ожидается завершение повторного прогона; предыдущий baseline — 95,0% statements |
| Локальный Docker | Недоступен: `docker: command not found` |
| Локальный PostgreSQL | Отдельный URL не задан; серверные проверки подтверждены GitHub CI, не локально |

Локальная `dist/` содержит артефакты нескольких версий. Для любого релизного build использовать чистый каталог/чистый CI checkout: workflow ожидает ровно один wheel и один sdist.

## Внешние checks текущего main

Компактная выгрузка сохранена в `reports/github-checks-final.log`.

- Python 3.10, 3.11, 3.12 — success.
- PostgreSQL lifecycle integration — success.
- pre-commit, docs, Build and check distributions — success.
- Publish to TestPyPI в main workflow — success.
- **Check Docker Hub login and public repository — failure** в manual run `52750112374`, 12:38:27 UTC.
- Публичная annotation этого check: `Error response from daemon ... unauthorized: incorrect username or password`.
- Docker Hub repository `pysatl/pysatl-experiment` существует, активен и публичен. Проблема относится к аутентификации, а не к видимости репозитория.

Источник failure: [Docker Hub check](https://github.com/PySATL/pysatl-experiment/actions/runs/52750112374/job/163269665909). Не утверждается, что секреты отсутствуют: GitHub сообщает именно об отклонённых учётных данных.

## Исправления и добавления этого аудита

- Большой `tests/integration/test_full_smoke.py` для всего CLI-жизненного цикла.
- Кроссплатформенные тестовые исправления: BOM UTF-8, временные файлы Windows, допустимое имя SQLite на Windows.
- Явная типизация `BinaryIO` для временных файлов в `experiment_plan_builder.py`.
- Удалён устаревший документирующий блок параметров в `loggers/context.py`, вызывавший griffe warnings.
- Актуальный диздок 2.1 и канонический draw.io с C1/C2/C3/C4, общей и покомпонентными класс-диаграммами.
- `codeassistant/EXPERIMENT_CHEATSHEET.md`, `RELEASE_NOTES_v1.0.0.md`, `TESTING.md` и этот отчёт.

Эти локальные изменения **не входят** в уже опубликованный `v1.0.0`, пока не будут отдельно reviewed, committed и выпущены.

## Что нужно перед следующим релизом

1. **Разобрать рабочее дерево.** Review и commit только нужных изменений; не включать `.tmp_api/`, `docs/api/`, `presentation_update/`, `reports/` и прочие локальные артефакты без отдельного решения.
2. **Повторить CI на новом коммите.** Особенно все Python, PostgreSQL, новый полный smoke, clean wheel и Docker release checks.
3. **Исправить Docker Hub credentials.** Проверить `DOCKERHUB_USERNAME`/`DOCKERHUB_TOKEN`, права записи и успешный manual **PySATL CI** на `main` до нового тега.
4. **Дождаться зелёного coverage-прогона** и зафиксировать фактический процент. План до 100% — в `codeassistant/TESTING.md`; сам процент не является блокером уже опубликованного `v1.0.0`.
5. **Выбрать новый тег.** Локальные изменения нельзя выпускать повторно как `v1.0.0`; для исправлений подготовить patch-версию, например `v1.0.1`, с отдельными release notes.
6. **Проверить совпадение артефактов:** тег ↔ wheel/sdist version ↔ Docker image version, успешный clean install, PDF и Docker smoke.

## Практический вывод

- Пользователю уже можно устанавливать `pysatl-experiment==1.0.0` из PyPI или использовать `pysatl/pysatl-experiment:v1.0.0`.
- Текущий `main` по исходному коду не содержит post-release функциональных отличий от тега.
- Новый выпуск локальных исправлений и документации не начинать до устранения красного Docker Hub login check и завершения проверок рабочего дерева.
