# design-docs — дизайн-документ и диаграммы

## current/ — актуальная архитектура (версия 2.1, main @ 2ed1762)

- `PySATL-experiment_Дизайн-документ_RU.docx` — основной документ (19 разделов).
- `PySATL-experiment_Design_Document_EN.docx` — английская версия (зеркало, более компактная).
- `diagrams/PySATL-experiment_architecture.drawio` — **все диаграммы в существующем файле проекта**:
  c1_context, c2_components, run_lifecycle, c3_execution, c3_configuration,
  c4_providers_steps, c4_configuration_types, полная c4_all_classes и отдельные
  c4_classes_* для компонентов — редактируемые; experiment_architecture и
  database_schema — встроены как SVG-изображения. Открывается в diagrams.net.
- `diagrams/class_inventory.md` — полный список классов с модулями и базовыми типами;
  собирается из AST всех модулей, включая вложенные и локальные классы.
- `diagrams/generate_diagrams.py` и `diagrams/class_diagrams.py` — генераторы PNG + drawio
  (`python design-docs/current/diagrams/generate_diagrams.py`).
- `diagrams/experiment_architecture.*`, `diagrams/database_schema.*` — копии диаграмм
  из `docs/diagrams/` репозитория (main @ 2ed1762).
- `build_document_ru.py`, `build_document_en.py` — сборка docx
  (`python design-docs/current/build_document_ru.py`).

## legacy/ — предыдущая реализация (только для истории)

Дизайн-документ v1.0 (август 2026, RU/EN), drawio-диаграммы old/new classes/components
и отчёт о сверке от 17.10.2026. Описывают архитектуру, удалённую из рабочего дерева;
сам код доступен в истории Git.

## Синхронизация с Google Docs

Файл docx загружается в Google Документы через «Файл → Открыть → Загрузить»
(или заменой содержимого существующего документа). Диаграммы для вставки как картинок —
PNG из `current/diagrams/`; для редактирования — drawio в diagrams.net.
