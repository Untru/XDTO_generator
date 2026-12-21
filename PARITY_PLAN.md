# План полного аудита паритета (без реализации)

Цель: получить **детальный список расхождений** между `metadata_tools` и
`XDTO_generator` по каждому направлению и **предложения**, что и как перенести
с учётом правил нашего проекта. На этом этапе ничего не реализуется: только
инвентаризация, сравнение и решения.

Документ — задание для суб-агентов. Каждый агент получает группу старых
файлов, читает обе стороны, пишет отчёт в `analysis/parity/`.

---

## 1. Что считается результатом

Для каждого направления:

1. `analysis/parity/G<N>.md` — человекочитаемый отчёт:
   * что делает старый код (возможности, а не файлы);
   * что уже есть у нас (файл/функция);
   * расхождения и потери;
   * предложения: перенести / переписать / не переносить, с обоснованием.
2. `analysis/parity/G<N>.json` — машинный список находок по схеме §4.
3. `analysis/parity/G<N>.questions.md` — вопросы, на которые агент не смог
   ответить по коду (платформенные эффекты, неоднозначные правила).

После всех групп — сводный `analysis/parity/FULL.md` + `backlog.csv`
(отдельный агент-сборщик, §7).

Волна 0 уже выполнена: `analysis/parity/INDEX.md` (состав групп),
`finding.schema.json` + `validate.py` (машинная схема §4), шаблоны
`TEMPLATE.G.md` / `TEMPLATE.questions.md`. Состав групп берётся из
`INDEX.md`: он обновлён под фактическое дерево, в отличие от §3 ниже.

**Запрещено** в этом этапе: править `xgen/`, `data/`, тесты; запускать
платформу; копировать код; «улучшать» старый проект.

---

## 2. Правила проекта, которые обязан учитывать каждый агент

Источники: `GOAL.md`, `ARCHITECTURE.md`, `RULES.md`, `PARITY.md`,
`CAPABILITIES.md`.

| Правило | Следствие для предложения |
|---|---|
| Ноль внешних зависимостей | только stdlib; данные — JSON/XML в `data/` |
| Шаблон — пустышка | значения платформы живут в `data/defaults`, не в шаблоне |
| Данные вместо ветвлений | новая возможность → запись реестра (`DOMAINS`, `CHILDREN`, `PRODUCERS`) |
| Один вариант — одно свойство | парные объекты отличаются только проверяемым свойством |
| Маркер → uuid → имя | идентичность из маркера, не из имени файла |
| Истина — платформа | XSD/XDTO только подсказки; порядок — из выгрузки |
| Бюджеты | модуль ≤ 1500; ключевой ≤ 3000; ядро ≤ 15000; функция ≤ 60 |
| Перенос = возможность + тест + реестр | без теста статус не `done` |
| Старый проект read-only | правки только в отчётах `analysis/parity/` |
| Комментарии не удалять | предложения не должны требовать чистки комментариев |

Три правила метода (добавлены после сверки документов с кодом):

1. **Приоритет источников:** код и данные → `CAPABILITIES.md` /
   `data/capabilities.json` → `PARITY.md` → §3 этого плана. Документ,
   противоречащий коду, — это находка (`direction: docs`, `proposal: data`),
   а не повод выбрать удобную сторону. Пример: `PARITY.md` §3 пишет
   «`standard_variants` — нет», а в дереве есть `xgen/cases/standard.py`,
   `nested.py`, `eds.py`, `predefined.py`.
2. **Мост в реестр:** у находки есть `registry_id` — id из
   `data/capabilities.json` (`scripts[].id`, `modules[].id`,
   `ported_extra.id`, `not_ported.id`). Нет записи — `null` и пометка
   «требует новой записи» в §5 отчёта.
3. **Данные старого проекта в области аудита:** `template/*.json`,
   `template/<Коллекция>/*.json`, `template/examples/*.json` (лежат в корне
   `metadata_tools`, не в `Core/`). Факты сверки — `INDEX.md` §4.

Если предложение нарушает правило — агент обязан это явно указать
(`violates: ...`) и предложить альтернативу.

---

## 3. Группы и назначение файлов

Старые файлы — `metadata_tools\Core\...`.
Наши — `XDTO_generator\xgen\...`.
Данные — `metadata_tools\template\...` (старые, read-only) и
`XDTO_generator\data\...` (наши).

Актуальные списки со строками и фактическими фактами сверки —
`analysis/parity/INDEX.md`. Ниже — назначение и вопросы; если состав
расходится с `INDEX.md`, прав `INDEX.md`.

### G1. XDTO-модель, ресурсы, шаблоны

Старые: `xdto_model.py` (206), `res_bundle.py` (403),
`template_render.py` (160), `type_desc.py` (77), `schemas.py` (71),
`gen_enum_json.py` (159).
Наши: `model/xdto.py` (212), `model/res.py` (403), `render.py` (207),
`schema.py` (230), `values.py` (328: `TypeDescription`), `xmlwrite.py` (88).
Данные: `data/schema/*.json`, `data/templates/*_template.xml`, `template/README.md`.

Вопросы:
* состав/порядок свойств, enum, роли, генерируемые типы — совпадают?
* как старый шаблонный движок обрабатывает partials/условия/циклы и чем
  отличается от `render.py`?
* `type_desc.py`: какие формы типов мы не умеем?
* `schemas.py`: что берётся из XSD и где XSD ошибается?

### G2. Ядро матрицы

Старые: `xdto_matrix.py` (772/858), `xdto_props.py` (377),
`gen_xdto_matrix.py` (2401), `gen_matrix_all.py` (98),
`run_matrix_all.py` (83).
Наши: `cases/variants.py` (326), `values.py` (328), `generate.py` (274),
`identity.py` (67), `coverage.py` (263), `cases/helpers.py` (138),
`cases/standard.py` (129), `cases/nested.py` (76), `coverage_compare.py` (120),
`commands/gen.py` (265), `xmlwrite.py` (88).
Данные: `template/matrix_rules.json` (старый) против
`data/templates/matrix_rules.json` (наш): 28 ключей там и там, отличаются
только `excludedChildByKind` и `propertyDependencies` (см. `INDEX.md` §4).

Вопросы:
* почему наш `matrix_rules.json` отличается от старого в двух ключах: что
  добавлено, откуда взято, чем подтверждено платформой?
* каждый ключ `matrix_rules.json` — где читается старым и нашим кодом?
* все генераторы вариантов (объект, дети, стандартные, ТЧ-реквизиты,
  nestedChains, EDS, flagBlocks, predef) — статус и цена переноса;
* `_present`, `_minimal`, `_apply_dependencies`, `_drop_standard_attributes`,
  `_form_for_property`, `selfPaths`, `typeDescriptions` — эквивалентность;
* `helper_specs`/`update_dbcfg.json` — полнота (32 объекта);
* формат `_manifest.json`: что читают потребители.

### G3. Сборка объектов и конфигурации

Старые: `template_object.py` (555), `template_configuration.py` (95),
`gen_kind_template.py` (526), `gen_config_tree.py` (740),
`gen_defined_types4.py` (174), `build_document_from_template.py` (193),
`make_empty_config.py` (100).
Наши: `generate.py` (274), `children.py` (78), `defaults.py` (136),
`cases/expand.py` (73), `cases/helpers.py` (138), `commands/gen.py` (265),
`defaults_probe.py` (294), `render.py` (207), `model/platform.py` (68).
Данные: `data/templates/<Коллекция>/*.json` — 49 файлов, все побайтово
равны старым (`INDEX.md` §4), поэтому вопрос о потере полей дескрипторов
снят; `Configuration_template.xml` и `Template_template.xml` отличаются
осознанно (наш шаблон — пустышка).

Вопросы:
* какие поля спецификации старый `_data` разворачивает, а мы — нет
  (формы, макеты, команды, urlTemplates, каналы, операции, predefined,
  стандартные реквизиты/ТЧ, commandGroups);
* порядок объявлений в `Configuration.xml`, `ContainedObject`, язык;
* `gen_kind_template`/`gen_config_tree`: как получены наши дескрипторы
  (файлы равны побайтово, поэтому вопрос о потере полей — только о
  происхождении, не о содержимом: роли, `unsupportedChildren`,
  `tabularSectionPrefixes` на месте);
* `gen_defined_types4` и `build_document_from_template`: нужны ли как
  отдельные возможности или покрыты дефолтами.

### G4. Дети, стандартные части, EDS, макеты

Старые: `gen_attribute_matrix.py` (1262), `gen_catalog_object_matrix.py` (358),
`gen_eds_matrix.py` (457), `analyze_attribute_matrix.py` (722),
`build_sheet_vocabulary_sets.py` (158), `gen_template_matrix.py` (303).
Наши: `cases/children.py` (112), `cases/variants.py` (326),
`cases/expand.py` (73), `cases/sheets.py` (43), `bodies/forms.py` (135),
`bodies/sheets.py` (117), `cases/form_elements.py` (54),
`cases/standard.py` (129) и `cases/nested.py` (76) — владелец G4, G2
ссылается на их статус.
Данные: `data/forms.json`, `data/defaults/standard/*.json`,
`data/templates/style_values.json`.

Вопросы:
* характеристики реквизита/ТЧ: какие слоты проверены старым, какие у нас;
* стандартные реквизиты и стандартные ТЧ — точный состав вариантов;
* EDS: 182 варианта и вложенные каталоги (`Tables`, `Cubes/DimensionTables`);
* макеты: словарь 205 случаев, картинки `v8ui:`, DrawingLine;
* `analyze_attribute_matrix`: какие выводы о слотах `{27,…}` ещё не в данных.

### G5. Тела, ассеты, стили

Старые: `external_files.py` (130), `stub_content.py` (512), `stub.py` (66),
`gen_style_values.py` (48), `probe_style_codes.py` (274),
`probe_vocab_gaps.py` (284), `audit_vocab_names.py` (245),
`mxl_to_xlsx.py` (1207).
Наши: `bodies/files.py` (114), `bodies/forms.py` (135),
`bodies/sheets.py` (117), `data/bodies.json`, `data/forms.json`,
`data/templates/style_values.json`, `cases/sheets.py` (43).
Данные: `data/pictures.json`, `data/bodies.json`; `data/templates/style_values.json`
побайтово равен старому (`INDEX.md` §4), поэтому вопрос — не о полноте файла,
а о том, что старый код делал поверх него.

Вопросы:
* какие внешние свойства старый пишет, а мы объявили `optional`;
* обязательность тел для загрузки (Picture, Template, Style, Schedule);
* `stub_content`: какие заглушки тел мы не умеем;
* `mxl_to_xlsx` — отдельная утилита или источник словаря макетов;
* стили: полнота `style_values.json` против `gen_style_values`/`probe_*`.

### G6. Доказательства и платформенные прогоны

Старые: `verify_xdto_matrix.py` (376), `cf_cycle.py` (152),
`platform_matrix_cycle.py` (111), `verify_empty_defaults.py` (245),
`compare_template_matrix.py` (211), `coverage_compare.py` (123),
`verify_descriptor_structure.py` (149), `build_dump_index.py` (93),
`diff_catalog_properties.py` (258), `analyze_corpus_types.py` (176),
`import_type_code_fixture.py` (209).
Наши: `verify/round_trip.py` (151), `verify/pair.py` (84),
`pair/build.py` (118), `proof/manifest.py` (50), `proof/digest.py` (36),
`platform/designer.py` (51), `platform/ibcmd.py` (53),
`platform/compare_report.py` (94), `defaults_probe.py` (294),
`coverage.py` (263), `coverage_compare.py` (120).

Вопросы:
* какие проверки старого не покрыты двумя кругами (нормализации, порядок
  ссылок, edge-числа, typed empty, WSDL);
* `coverage_compare` — нужен ли как отдельный отчёт v1/v2;
* `diff_catalog_properties` и `analyze_corpus_types` — это методики
  получения данных; что из них ещё не стало `data/`;
* `verify_descriptor_structure`/`build_dump_index` — нужны ли в новом
  проекте как инструменты или это разовые исследования.

### G7. CF-контейнер и файловые слои

Старые: `v8_container.py` (454), `v8unpack.py` (30), `cfproject.py` (291),
`config.py` (690), `io.py` (271), `extract.py` (464).
Наши: `cf/container.py` (293), `cf/write.py` (178), `cf/tree.py` (34),
`paths.py` (24), `errors.py` (7).

Вопросы:
* Format15/16: чтение, запись, вложенные контейнеры, сжатие — эквивалентность;
* `cfproject`/`config`/`io`/`extract`: какие операции над `.cf`/`.cfproj`
  не перенесены и нужны ли они цели;
* безопасность имён, BOM, кодировки, большие файлы;
* байт-в-байт сборка: на каких корпусах проверена.

### G8. Bracket/бинарный дамп, канонический объект, слоты

Старые: `bformat.py` (1013), `bracket.py` (216), `canonical.py` (851),
`slots.py` (44), `node_fields.py` (368), `merge_settings.py` (376).
Наши: нет прямого аналога; `cf/container.py`, `cf/write.py`, `schema.py`,
`NUMERIC_SCAN.md`.

Рамка группы: 2 868 старых строк без аналога. Требуется решение
«нужно / не нужно для продукта» по каждому модулю, а не перенос
функций. Ожидаемый итог — 6-10 находок `decide`/`skip` с причиной.

Вопросы:
* какие возможности нужны нашему продукту (чтение CF-дампа, поля узлов,
  склейка настроек) и почему не перенесены;
* `canonical.py`: нужна ли канонизация для сравнения тел;
* что из этого — отдельный продукт, а не часть генератора;
* предложить: перенести / не переносить / заменить.

### G9. GUI, буфер обмена, конфигурация путей

Старые: `gui_base.py` (237), `clipboard.py` (194), `config_paths.py` (29),
`Core/__main__.py` (156), `Core/__init__.py` (22).
Наши: `cli.py` (341), `commands/gen.py` (265), `__main__.py` (3).

Вопросы:
* какие пользовательские сценарии старого CLI не покрыты нашим;
* нужно ли GUI/буфер обмена вообще (скорее нет — зафиксировать решение);
* карта команд: старая ↔ новая, что потеряно.

---

## 4. Схема находки (JSON)

Один файл — массив объектов. Каждое поле обязательно; значение может быть
`null` (это различает «нет ответа» и «забыл заполнить»). Схема для
редакторов — `analysis/parity/finding.schema.json`, инварианты —
`analysis/parity/validate.py`.

```json
{
  "id": "G2-001",
  "direction": "matrix",
  "owner": "G2",
  "old": {"path": "Core/xdto_matrix.py", "symbol": "standard_variants",
          "lines": "423-468"},
  "new": {"path": "xgen/cases/standard.py", "symbol": null},
  "status": "missing",
  "capability": "варианты по свойствам стандартных реквизитов",
  "evidence": "цитата/поведение, 1-3 строки",
  "impact": "P0",
  "proposal": "migrate",
  "target": "xgen/cases/standard.py",
  "data": ["matrix_rules.standardAttributePropertyExclusions"],
  "tests": ["tests/test_standard.py"],
  "platform_proof": true,
  "rules_check": "не нарушает",
  "estimate": "M",
  "risks": "нужны имена стандартных реквизитов из дефолтов",
  "reason": null,
  "registry_id": "xdto_matrix",
  "depends_on": []
}
```

Значения:
* `status`: `ported` | `partial` | `missing` | `replaced` | `not_applicable`;
* `impact`: `P0` (ломает корректность/загрузку), `P1` (покрытие),
  `P2` (удобство/диагностика);
* `proposal`: `migrate` | `rewrite` | `data` | `skip` | `decide`;
* `estimate`: `S` (<100 строк), `M` (100–400), `L` (>400);
* `owner`: `G1`…`G9` — кто принимает решение; может отличаться от группы
  файла (тогда — `depends_on` на запись владельца, §6);
* `reason`: причина для `skip`/`not_applicable`; для остальных `null`;
* `registry_id`: id записи в `data/capabilities.json` или `null`;
* `depends_on`: id находок, без которых решение не сделать (пустой массив —
  если зависимостей нет).

Правила заполнения:
* `ported`/`replaced` требуют `new.path` и непустой `tests`;
* `missing` без `proposal` запрещён, `missing`/`partial` требуют `target`;
* `skip`/`not_applicable` требуют `reason` (дубль, другой продукт,
  запрещено правилами);
* `proposal: data` требует непустой `data`;
* `migrate`/`rewrite` требуют `old.path`;
* `rules_check`: «не нарушает» | «violates: <правило и следствие>» |
  «не проверено: <что мешает>»;
* `evidence` — 1-3 строки с `file:line`, не эссе (лимит 400 символов);
* нельзя писать «примерно», «возможно» — только проверяемое утверждение
  или вопрос в `questions.md`.

---

## 5. Промпт суб-агенту (шаблон)

```text
Ты — аудитор паритета. Работаешь ТОЛЬКО на чтение.

Старый проект: metadata_tools (read-only).
Новый проект: XDTO_generator.
Твоя группа: G<N> «<название>».

Файлы группы (старые): <список с путями и строками>.
Наши файлы: <список>.

Прочитай:
1. GOAL.md, ARCHITECTURE.md, RULES.md, PARITY.md, CAPABILITIES.md
   и analysis/parity/INDEX.md (состав группы и факты сверки данных);
   по теме группы — TEMPLATES.md, DEFAULTS.md, PAIR_MODE.md;
2. старые файлы группы целиком;
3. наши файлы, которые объявлены парой;
4. data/templates/matrix_rules.json и data/templates/update_dbcfg.json,
   если группа их касается.

Состав файлов и строк бери из INDEX.md. Если §3 плана расходится
с деревом — правы дерево и INDEX.md; расхождение оформи находкой
(direction: docs).

Задача: для каждой возможности старого кода (функция, правило, поле данных,
файл-артефакт) установить:
* что именно она делает (по коду, с цитатой);
* есть ли эквивалент у нас (файл/функция/данные) и чем отличается;
* если нет — что потеряно для пользователя;
* предложение: migrate / rewrite / data / skip / decide, с целевым модулем
  и тестами, С УЧЁТОМ правил проекта (см. §2 PARITY_PLAN.md).

Ограничения:
- не правь ничего, кроме analysis/parity/G<N>.{md,json,questions.md};
- не запускай платформу;
- не копируй код;
- не выдумывай: неизвестное — в questions.md;
- ссылайся на file:line;
- пиши по-русски.

Формат: §4 PARITY_PLAN.md. Проверь себя: каждый старый публичный символ и
каждый ключ правил группы имеет статус; нет статуса без evidence.
Перед сдачей: `python analysis/parity/validate.py G<N>.json` — ноль ошибок.
```

### Полный пример для G2

```text
Ты — аудитор паритета. Работаешь ТОЛЬКО на чтение.
Старый проект: metadata_tools (read-only).
Новый проект: XDTO_generator.
Группа G2 «Ядро матрицы».

Старые файлы:
- Core/xdto_matrix.py
- Core/xdto_props.py
- Core/scripts/gen_xdto_matrix.py
- Core/scripts/gen_matrix_all.py
- Core/scripts/run_matrix_all.py

Наши файлы:
- xgen/cases/variants.py
- xgen/cases/standard.py
- xgen/cases/nested.py
- xgen/values.py
- xgen/xmlwrite.py
- xgen/generate.py
- xgen/identity.py
- xgen/coverage.py
- xgen/coverage_compare.py
- xgen/cases/helpers.py
- xgen/commands/gen.py

Прочитай также GOAL.md, ARCHITECTURE.md, RULES.md, PARITY.md,
CAPABILITIES.md, data/templates/matrix_rules.json,
data/templates/update_dbcfg.json.

Ответь на вопросы:
1. Для каждого ключа matrix_rules.json: где читается старым кодом, где нашим,
   что не реализовано.
2. Для каждого генератора вариантов (variant_specs, child_variants,
   tabular_section_attribute_variants, standard_variants, standard_ts_variants,
   nested_child_variants, eds_children_variants, predefined_variants,
   flag_variants): статус, что именно делал, что у нас, цена переноса.
3. Эквивалентность _present, _minimal, _values, _objects_for_property,
   _apply_dependencies, _drop_standard_attributes, _form_for_property.
4. helper_specs/update_dbcfg: полнота и корректность имён refPool.
5. Формат _manifest.json и кто его читает.

Пиши в analysis/parity/G2.md, G2.json (§4 PARITY_PLAN.md), G2.questions.md.
Каждая находка — с file:line и evidence. Не правь xgen/ и data/.
```

---

## 6. Порядок запуска

| Волна | Кто | Почему так |
|---|---|---|
| 0 | подготовка: зафиксировать список групп, схему, шаблон | без общего формата отчёты не склеятся |
| 1 | G1, G2, G3, G4, G7 параллельно | ядро: модель, матрица, сборка, дети, CF |
| 2 | G5, G6, G8, G9 параллельно | тела, доказательства, бинарный слой, CLI |
| 3 | сборщик `FULL` | дедуп, приоритеты, backlog |
| 4 | красная команда (1 агент) | все P0 + случайные 10% P1/P2 по исходникам |

Правила параллельности:
* группы не пересекаются по старым файлам;
* если файл нужен двум группам — он остаётся в одной, вторая ссылается;
* спорные находки помечаются `"owner": "<владелец>"` и `depends_on`.

Общие файлы (владелец один, второй только ссылается):

| Файл/данные | Владелец | Ссылается |
|---|---|---|
| `xgen/generate.py` | G3 (сборка) | G2 (матрица) |
| `xgen/cases/variants.py` | G2 | G4 |
| `xgen/cases/children.py`, `standard.py`, `nested.py` | G4 | G2 |
| `xgen/cases/expand.py` | G3 | G4 |
| `xgen/cases/sheets.py` | G4 | G5 |
| `xgen/cases/helpers.py` | G2 | G3 |
| `xgen/commands/gen.py` | G2 | G3, G9 |
| `xgen/bodies/forms.py`, `bodies/sheets.py` | G5 | G4 |
| `xgen/coverage.py` | G2 | G6 |
| `xgen/coverage_compare.py` | G6 | G2 |
| `xgen/defaults_probe.py` | G6 (метод) | G3 (данные дефолтов) |
| `template/matrix_rules.json`, `data/templates/matrix_rules.json` | G2 | G4, G6 |
| `data/templates/style_values.json` | G5 | G4 |
| `data/forms.json` | G5 (данные) | G4 (чтение) |

Красная команда (§6, волна 4): проверяет **все** P0 и случайные 10%
P1/P2; seed выборки записывается в `FULL.md`, чтобы проверку можно было
повторить. Проверка — по исходникам: цитата существует, статус совпадает
с кодом, `target` ведёт в реальный модуль.

Ожидаемый объём: 9 отчётов, 150–300 находок, 30–60 P0/P1.

---

## 7. Сводный отчёт и приоритизация

Сборщик делает `FULL.md`:

0. `python analysis/parity/validate.py` — ноль ошибок, иначе сборка
   не начинается;
1. таблица «направление → ported/partial/missing/replaced»;
2. P0: что ломает загрузку/корректность (раньше остального);
3. P1: покрытие (свойства, дети, стандартные части, EDS);
4. P2: диагностика, отчёты, CLI;
5. backlog.csv: `id, owner, priority, capability, proposal, target, estimate,
   tests, platform_proof, registry_id, depends_on` — генерируется
   `python analysis/parity/backlog.py` (не руками: порядок по impact,
   дубли, циклы `depends_on`);
6. конфликты между группами и решения по ним;
7. явный список `skip` с причиной;
8. расхождения документов с кодом (`direction: docs`) — отдельным списком,
   чтобы обновление `PARITY.md` не потерялось среди переносов.

Критерий готовности аудита:
* ни одного `status` без evidence;
* ни одной `missing` без `proposal`;
* каждый ключ правил и каждый файл данных имеет владельца и статус;
* каждый P0 имеет тест и (если нужно) платформенное доказательство;
* отчёт не предлагает решений, нарушающих §2.

---

## 8. Риски и меры

| Риск | Мера |
|---|---|
| агент «дочитывает» смысл и выдумывает | требовать цитату/file:line, неизвестное — в questions |
| разные форматы отчётов | схема §4 + валидация JSON при сборке |
| дубли находок | id по группе, дедуп по `(old.path, old.symbol, capability)` |
| потеря P0 в объёме | отдельная сортировка по impact, ручная проверка сборщиком |
| предложения против правил | поле `rules_check`, красная команда проверяет все P0 и 10% P1/P2 |
| расползание по времени | волны, лимит группы — 1 проход чтения + отчёт |

---

## 9. Полнота назначения файлов

Ни один старый модуль не остаётся без группы (проверка при сборке).
`mxl_to_xlsx — копия.py` — дубль, в аудит не входит.

| Группа | Старые файлы |
|---|---|
| G1 | `xdto_model.py`, `res_bundle.py`, `template_render.py`, `type_desc.py`, `schemas.py`, `scripts/gen_enum_json.py` |
| G2 | `xdto_matrix.py`, `xdto_props.py`, `scripts/gen_xdto_matrix.py`, `scripts/gen_matrix_all.py`, `scripts/run_matrix_all.py` |
| G3 | `template_object.py`, `template_configuration.py`, `scripts/gen_kind_template.py`, `scripts/gen_config_tree.py`, `scripts/gen_defined_types4.py`, `scripts/build_document_from_template.py`, `scripts/make_empty_config.py` |
| G4 | `scripts/gen_attribute_matrix.py`, `scripts/gen_catalog_object_matrix.py`, `scripts/gen_eds_matrix.py`, `scripts/analyze_attribute_matrix.py`, `scripts/build_sheet_vocabulary_sets.py`, `scripts/gen_template_matrix.py` |
| G5 | `external_files.py`, `stub_content.py`, `stub.py`, `scripts/gen_style_values.py`, `scripts/probe_style_codes.py`, `scripts/probe_vocab_gaps.py`, `scripts/audit_vocab_names.py`, `scripts/mxl_to_xlsx.py` |
| G6 | `scripts/verify_xdto_matrix.py`, `scripts/cf_cycle.py`, `scripts/platform_matrix_cycle.py`, `scripts/verify_empty_defaults.py`, `scripts/compare_template_matrix.py`, `scripts/coverage_compare.py`, `scripts/verify_descriptor_structure.py`, `scripts/build_dump_index.py`, `scripts/diff_catalog_properties.py`, `scripts/analyze_corpus_types.py`, `scripts/import_type_code_fixture.py` |
| G7 | `v8_container.py`, `v8unpack.py`, `cfproject.py`, `config.py`, `io.py`, `extract.py` |
| G8 | `bformat.py`, `bracket.py`, `canonical.py`, `slots.py`, `node_fields.py`, `merge_settings.py` |
| G9 | `gui_base.py`, `clipboard.py`, `config_paths.py`, `Core/__main__.py`, `Core/__init__.py` |

Итого: 29 модулей `Core/*.py` + 31 скрипт `Core/scripts/*.py` (без бэкапов
и файла-копии) = **60 файлов**, все распределены.

Проверено по дереву 2026-12-02: в `Core/` 29 `.py`, в `Core/scripts` 32 `.py`
(31 уникальных + `mxl_to_xlsx — копия.py`), сумма совпадает.

### Данные старого проекта (тоже в аудите)

| Путь | Файлов | Кто читает | Владелец |
|---|---|---|---|
| `template/matrix_rules.json` | 1 | `xdto_matrix`, `gen_xdto_matrix` | G2 |
| `template/update_dbcfg.json` | 1 | `helper_specs` | G2 |
| `template/style_values.json` | 1 | `gen_style_values`, `xdto_props` | G5 |
| `template/<Коллекция>/*.json` | 49 | `template_object`, `gen_kind_template` | G3 |
| `template/examples/*.json` | 30 | `build_document_from_template`, скрипты | G2, G3 |
| `template/*_template.xml` | 3 | `template_render`, `template_configuration` | G1 |

Сверка с `data/templates/` (хеши, `INDEX.md` §4): 49 дескрипторов,
30 примеров, `update_dbcfg.json`, `style_values.json`,
`Predefined_template.xml`, `README.md` — побайтово равны; отличаются
`matrix_rules.json` (два ключа) и `Configuration_template.xml` /
`Template_template.xml` (осознанная пустышка).

---

## 10. Что дальше (после аудита)

Только после `FULL.md` и утверждения списка:

1. перенос P0 (по одной возможности, с тестом и записью в `CAPABILITIES`);
2. перенос P1 по направлениям (стандартные части → ТЧ → nested → EDS);
3. `combine` и два круга на полном наборе;
4. обновление `PARITY.md` фактическим статусом.

---

## 11. Волна 0: сделано и что осталось

Артефакты (созданы 2026-12-02):

| Артефакт | Назначение |
|---|---|
| `analysis/parity/INDEX.md` | состав групп, строки, владельцы направлений, факты сверки данных |
| `analysis/parity/finding.schema.json` | JSON Schema §4 |
| `analysis/parity/validate.py` | инварианты §4, только stdlib |
| `analysis/parity/TEMPLATE.G.md` | шаблон отчёта группы |
| `analysis/parity/TEMPLATE.questions.md` | шаблон вопросов |
| `analysis/parity/README.md` | порядок работы и приёмка |

Что проверено валидатором: пустой набор → «нет файлов G*.json»;
битая находка → перечисление нарушений (статус без evidence-полей,
`missing` без `target`, `skip` без `reason`, дубль id).

Техдолг документов, найденный при подготовке (не исправлялся, чтобы не
смешивать аудит с правкой нормативных файлов):

| Документ | Расхождение | Что делать |
|---|---|---|
| `PARITY.md` §3 | `standard_variants`/`standard_ts_variants`/`nestedChains`/EDS/`predefined` — «нет», при этом есть `xgen/cases/standard.py`, `nested.py`, `eds.py`, `predefined.py` | G4 подтверждает статус находкой `docs` |
| `CAPABILITIES.md` §2-3 | строки старых файлов не совпадают с деревом (`xdto_matrix` 858 против 772, `res_bundle` 469 против 403) | при сборке `FULL.md` выбрать один метод подсчёта |
| `ARCHITECTURE.md` §4 | «ядро 6 048 строк», метод подсчёта не указан | зафиксировать метод в `INDEX.md` §вступление |
| `PARITY_PLAN.md` §3 (до этой правки) | строки наших файлов отстали на коммит `d4d4913`, не было 7 модулей | исправлено, источник истины — `INDEX.md` |

Порядок дальше — §6: волна 1 (G1, G2, G3, G4, G7), затем волна 2,
сборщик `FULL.md`, красная команда.
