# Индекс аудита паритета (G0)

**Статус:** волна 0 выполнена. Дальше — только чтение и отчёты в этой папке.
**Дата фиксации:** 2026-12-02, база `eff2235` (+ несохранённые правки дерева).
**Источник истины по составу:** этот файл. `PARITY_PLAN.md` §3 его дублирует;
если расходится — прав `INDEX.md`, а расхождение — дефект плана.

Дерево `xgen/` активно пополняется. Поэтому: числа строк — ориентир на
момент фиксации, **ищи по символам, а не по номерам**; если файл изменился
с момента фиксации, это не ошибка агента и не повод пересчитывать — в
отчёте пиши символ и диапазон на прочитанном состоянии.

Числа строк — непустые строки (`Measure-Object -Line`), как в
`PARITY_PLAN.md`. Объём — ориентир, не критерий.

---

## 1. Как пользоваться

1. Прочитать `PARITY_PLAN.md` §2 (правила проекта) и §4 (схема находки).
2. Прочитать **свою** строку в §2 этого файла: старые и наши файлы.
3. Писать только `G<N>.md`, `G<N>.json`, `G<N>.questions.md` в этой папке.
4. Проверять JSON: `python analysis/parity/validate.py`.
5. Статус группы в §2 обновлять самому (колонка «Статус»).

Шаблоны: `TEMPLATE.G.md`, `TEMPLATE.questions.md`.
Схема: `finding.schema.json` + `validate.py` (инварианты).

---

## 2. Группы

### G1. XDTO-модель, ресурсы, шаблоны — волна 1

| | Файлы (строк) |
|---|---|
| Старые | `Core/xdto_model.py` (206), `Core/res_bundle.py` (403), `Core/template_render.py` (160), `Core/type_desc.py` (77), `Core/schemas.py` (71), `Core/scripts/gen_enum_json.py` (159) |
| Наши | `xgen/model/xdto.py` (212), `xgen/model/res.py` (403), `xgen/render.py` (207), `xgen/schema.py` (230), `xgen/values.py` (328: `TypeDescription`), `xgen/xmlwrite.py` (88) |
| Данные | `data/schema/*.json`, `data/templates/*_template.xml`, `template/README.md` |

Статус: готов — 25 находок (P0 0, P1 8, P2 17): `G1.md`, `G1.json`, `G1.questions.md`.

### G2. Ядро матрицы — волна 1

| | Файлы (строк) |
|---|---|
| Старые | `Core/xdto_matrix.py` (772), `Core/xdto_props.py` (377), `Core/scripts/gen_xdto_matrix.py` (2401), `Core/scripts/gen_matrix_all.py` (98), `Core/scripts/run_matrix_all.py` (83) |
| Наши | `xgen/cases/variants.py` (328), `xgen/values.py` (328), `xgen/generate.py` (318), `xgen/identity.py` (67), `xgen/coverage.py` (263), `xgen/cases/helpers.py` (138), `xgen/cases/standard.py` (129), `xgen/cases/nested.py` (219), `xgen/cases/eds.py` (182), `xgen/cases/predefined.py` (36), `xgen/coverage_compare.py` (120), `xgen/commands/gen.py` (309), `xgen/xmlwrite.py` (88) |
| Данные | `template/matrix_rules.json` (старый, 19 729 Б), `data/templates/matrix_rules.json` (наш, 20 954 Б), `template/update_dbcfg.json`, `data/templates/examples/*.json` |

Статус: готов — 34 находки (P0 0, P1 7, P2 27): `G2.md`, `G2.json`, `G2.questions.md`; 5 предупреждений `ported` без `platform_proof` разобраны в §8. Снято/переписано по RED: G2-009, G2-014, G2-015, G2-026, G2-027, G2-028.

### G3. Сборка объектов и конфигурации — волна 1

| | Файлы (строк) |
|---|---|
| Старые | `Core/template_object.py` (555), `Core/template_configuration.py` (95), `Core/scripts/gen_kind_template.py` (526), `Core/scripts/gen_config_tree.py` (740), `Core/scripts/gen_defined_types4.py` (174), `Core/scripts/build_document_from_template.py` (193), `Core/scripts/make_empty_config.py` (100) |
| Наши | `xgen/generate.py` (318), `xgen/children.py` (93), `xgen/defaults.py` (136), `xgen/cases/expand.py` (73), `xgen/cases/helpers.py` (138), `xgen/commands/gen.py` (309), `xgen/defaults_probe.py` (294), `xgen/render.py` (207), `xgen/model/platform.py` (68), `xgen/form_model.py` (58), `xgen/cases/form_fields.py` (69) |
| Данные | `data/templates/<Коллекция>/*.json` (49 файлов), `data/templates/Configuration_template.xml`, `data/templates/Template_template.xml`, `data/defaults/**`, `data/forms_model.json` |

Статус: готов — 34 находки (P0 1, P1 11, P2 22): `G3.md`, `G3.json`, `G3.questions.md`. P0 — G3-016 (дедупликация деклараций `(вид, имя)`); G3-029 переведена в `partial` по коду (`generate.py:377-381`).

### G4. Дети, стандартные части, EDS, макеты — волна 1

| | Файлы (строк) |
|---|---|
| Старые | `Core/scripts/gen_attribute_matrix.py` (1262), `gen_catalog_object_matrix.py` (358), `gen_eds_matrix.py` (457), `analyze_attribute_matrix.py` (722), `build_sheet_vocabulary_sets.py` (158), `gen_template_matrix.py` (303) |
| Наши | `xgen/cases/children.py` (113), `xgen/cases/variants.py` (328), `xgen/cases/expand.py` (73), `xgen/cases/sheets.py` (43), `xgen/cases/standard.py` (129), `xgen/cases/nested.py` (219), `xgen/cases/eds.py` (182), `xgen/cases/predefined.py` (36), `xgen/cases/form_elements.py` (54), `xgen/cases/form_fields.py` (69), `xgen/bodies/forms.py` (161), `xgen/bodies/sheets.py` (117) |
| Данные | `data/forms.json`, `data/templates/style_values.json`, `data/defaults/standard/*.json` |

Статус: готов — 29 находок (P0 0, P1 14, P2 15): `G4.md`, `G4.json`, `G4.questions.md`. Снято по RED: G4-017 (опровергнутый P0), G4-015, G4-029, G4-031…034; добавлена G4-036 (домен `EDS_PATH_PROPS` даёт 7 пар с одинаковым XML).

### G5. Тела, ассеты, стили — волна 2

| | Файлы (строк) |
|---|---|
| Старые | `Core/external_files.py` (130), `Core/stub_content.py` (512), `Core/stub.py` (66), `Core/scripts/gen_style_values.py` (48), `probe_style_codes.py` (274), `probe_vocab_gaps.py` (284), `audit_vocab_names.py` (245), `mxl_to_xlsx.py` (1207) |
| Наши | `xgen/bodies/files.py` (114), `xgen/bodies/forms.py` (161), `xgen/bodies/sheets.py` (117), `xgen/cases/sheets.py` (43) |
| Данные | `data/bodies.json`, `data/forms.json`, `data/pictures.json`, `data/templates/style_values.json` |

Статус: готов — 25 находок (P0 0, P1 10, P2 15): `G5.md`, `G5.json`, `G5.questions.md`.

### G6. Доказательства и платформенные прогоны — волна 2

| | Файлы (строк) |
|---|---|
| Старые | `Core/scripts/verify_xdto_matrix.py` (376), `cf_cycle.py` (152), `platform_matrix_cycle.py` (111), `verify_empty_defaults.py` (245), `compare_template_matrix.py` (211), `coverage_compare.py` (123), `verify_descriptor_structure.py` (149), `build_dump_index.py` (93), `diff_catalog_properties.py` (258), `analyze_corpus_types.py` (176), `import_type_code_fixture.py` (209) |
| Наши | `xgen/verify/round_trip.py` (151), `xgen/verify/pair.py` (84), `xgen/pair/build.py` (118), `xgen/proof/manifest.py` (50), `xgen/proof/digest.py` (36), `xgen/platform/designer.py` (51), `xgen/platform/ibcmd.py` (53), `xgen/platform/compare_report.py` (94), `xgen/defaults_probe.py` (294), `xgen/coverage.py` (263), `xgen/coverage_compare.py` (120) |

Статус: готов — 33 находки (P0 0, P1 10, P2 23): `G6.md`, `G6.json`, `G6.questions.md`.

### G7. CF-контейнер и файловые слои — волна 1

| | Файлы (строк) |
|---|---|
| Старые | `Core/v8_container.py` (454), `Core/v8unpack.py` (30), `Core/cfproject.py` (291), `Core/config.py` (690), `Core/io.py` (271), `Core/extract.py` (464) |
| Наши | `xgen/cf/container.py` (293), `xgen/cf/write.py` (178), `xgen/cf/tree.py` (34), `xgen/paths.py` (24), `xgen/errors.py` (7) |

Статус: готов — 24 находки (P0 0, P1 5, P2 19): `G7.md`, `G7.json`, `G7.questions.md`. По RED: G7-001/002 доказаны индексированной фикстурой `tests/data/set.cf` + `test_cf.py` (9 passed), G7-003 → `replaced`, G7-004 → P2, G7-023 снята.

### G8. Bracket/бинарный дамп, канонический объект, слоты — волна 2

| | Файлы (строк) |
|---|---|
| Старые | `Core/bformat.py` (1013), `Core/bracket.py` (216), `Core/canonical.py` (851), `Core/slots.py` (44), `Core/node_fields.py` (368), `Core/merge_settings.py` (376) — всего 2 868 |
| Наши | прямого аналога нет; смежное — `xgen/cf/*`, `xgen/schema.py`, `NUMERIC_SCAN.md` |

Статус: готов — 10 находок (P0 0, P1 0, P2 10), 7 из них `skip`/`not_applicable`
с причиной: `G8.md`, `G8.json`, `G8.questions.md`. Рамка соблюдена:
инвентаризации функций нет, есть решение по каждому модулю.
Ключевое: `canonical.py` — не канонизация, а конвейер Transfer (skip);
`bformat` нужен только парсер тела со span для `NUMERIC_SCAN` (decide);
`node_fields` — источник данных для G4-010 (data).

### G9. GUI, буфер обмена, конфигурация путей — волна 2

| | Файлы (строк) |
|---|---|
| Старые | `Core/gui_base.py` (237), `Core/clipboard.py` (194), `Core/config_paths.py` (29), `Core/__main__.py` (156), `Core/__init__.py` (22) |
| Наши | `xgen/cli.py` (342), `xgen/__main__.py` (3), `xgen/commands/gen.py` (309) |

Статус: готов — 17 находок (P0 0, P1 2, P2 15): `G9.md`, `G9.json`, `G9.questions.md`.
Ключевое: `verify corpus` и `gen pair --values/--set/...` описаны в GOAL/PAIR_MODE, но CLI их не знает; GUI/буфер — осознанный `skip`.

---

## 3. Владение направлениями

Файл может читать несколько групп; **решение** принимает одна.

| Направление | Владелец | Читают также |
|---|---|---|
| Модель XDTO, `.res`, рендер, XSD-порядок | G1 | G3, G4 |
| Ключи `matrix_rules.json`, генераторы вариантов, манифест матрицы | G2 | G4, G6 |
| Сборка объекта/конфигурации, порядок деклараций, `_data` | G3 | G2, G4 |
| Дети: реквизиты, ТЧ, стандартные, EDS; словарь макетов | G4 | G2, G3, G5 |
| Тела и внешние файлы, стили, `mxl` | G5 | G4 |
| Доказательства, нормализации, отчёты покрытия | G6 | G2, G5 |
| CF-контейнер, `.cfproj`, извлечение | G7 | G6 |
| Бинарный слой: `bformat`, `bracket`, `canonical`, `slots`, `node_fields`, `merge_settings` | G8 | — |
| CLI, команды, пути, GUI/буфер | G9 | G2, G6 |

Правило: находка по чужому направлению помечается `"owner": "G<N>"`
и получает `depends_on` на запись владельца.

---

## 4. Данные: старое против нашего

Проверено хешами 2026-12-02.

| Старое (`metadata_tools/template/`) | Наше (`data/templates/`) | Факт | Владелец |
|---|---|---|---|
| `matrix_rules.json` | `matrix_rules.json` | 28 ключей там и там; отличаются только `excludedChildByKind` (228→333 Б) и `propertyDependencies` (1164→1863 Б) | G2 |
| `update_dbcfg.json` | `update_dbcfg.json` | побайтово равны | G2, G4 |
| `style_values.json` | `style_values.json` | побайтово равны | G5 |
| `Predefined_template.xml` | `Predefined_template.xml` | побайтово равны | G4 |
| `<Коллекция>/*.json`, 49 файлов | те же 49 | все 49 побайтово равны | G3 |
| `examples/*.json`, 30 файлов | те же 30 | все 30 побайтово равны | G2, G3 |
| `Configuration_template.xml` (10 354 Б) | 4 501 Б | **отличаются осознанно**: наш шаблон — пустышка (§2 плана) | G1, G3 |
| `Template_template.xml` (1 299 Б) | 2 069 Б | отличаются; объяснить в G1 | G1 |
| `README.md` | `README.md` | побайтово равны | G1 |

Следствия для аудита:

1. «Потеряны ли поля дескрипторов» — **снято**: 49 файлов равны побайтово.
   Вопрос G3 сужается до того, что старые **скрипты** делали поверх них.
2. `matrix_rules.json` у нас отличается — это находка G2 по определению:
   что именно добавлено, откуда взято и чем подтверждено платформой.
3. `examples/*.json` — не «нет, как в `PARITY.md`», а «есть копия, но
   генератор её не читает». Так и формулировать: данные скопированы,
   потребителя нет.
4. Старые данные лежат в `template/` в корне `metadata_tools`, а не в
   `Core/`. В `PARITY_PLAN.md` §9 они теперь перечислены отдельной таблицей.

---

## 5. Разрешение противоречий между источниками

Документы проекта написаны в разное время и уже расходятся с кодом.
Порядок приоритета:

1. **Код и данные** (что реально читается/пишется) — истина.
2. **`CAPABILITIES.md` / `data/capabilities.json`** — истина о статусе
   переноса; расхождение с кодом — находка (не «ошибка агента»).
3. **`PARITY.md`** — отчёт прошлого аудита; может устареть. Например,
   `PARITY.md` §3 говорит «`standard_variants` — нет», «EDS — нет»,
   «`predefined` — нет», при этом в дереве есть `xgen/cases/standard.py`
   (129 строк), `cases/nested.py` (219), `cases/eds.py` (182),
   `cases/predefined.py` (36).
4. **`PARITY_PLAN.md` §3** — задание, а не факт.

Требование: если документ противоречит коду — завести находку
`direction: docs`, `status: partial`, `proposal: data` (обновить документ)
и указать её в отчёте. Молча выбирать одну сторону запрещено.

---

## 6. Инвентари не совпадают (это нормально)

| Инвентарь | Состав | Где |
|---|---|---|
| `PARITY_PLAN.md` | 29 модулей `Core/*.py` + 31 скрипт (32-й — `mxl_to_xlsx — копия.py`, дубль) = 60 | §9 плана |
| `CAPABILITIES.md` / `data/capabilities.json` | 32 скрипта + 8 модулей генераторного кластера | реестр |

Это не ошибка: реестр отвечает «что перенесено», аудит — «что есть в старом
коде». Мост между ними — поле `registry_id` в находке: id из
`scripts[].id`, `modules[].id`, `ported_extra.id` или `not_ported.id`.
Если возможности в реестре нет — `registry_id: null` и пометка в §5 отчёта
(«требует новой записи»).

---

## 7. Готовность G0

Итог аудита (HEAD `fee37cb`): 231 находка, P0 1 / P1 67 / P2 163,
`migrate` 77, `data` 48, `rewrite` 33, `skip` 47, `decide` 26.
Красные команды: RED 23 проверено (14/6/3), RED2 8 (5/3/0). Конфликтов нет.
Сводка — `FULL.md`, машинный план — `backlog.csv`.

- [x] состав групп и файлов зафиксирован (этот файл);
- [x] схема находки — `finding.schema.json`, инварианты — `validate.py`;
- [x] шаблоны отчёта и вопросов;
- [x] правило приоритета источников (§5);
- [x] данные старого проекта включены в область аудита (§4);
- [x] критерий выборки красной команды — в `PARITY_PLAN.md` §6;
- [x] `validate.py` проверен на пустом наборе, на заведомо битой находке
  (10 ошибок) и на корректной (0 ошибок); `ruff check` — чисто;
- [x] `backlog.py` собирает `backlog.csv` и находит дубли/циклы
  (на первых отчётах нашёл цикл G6-013 ↔ G6-014 — исправлен автором);
- [x] две красные команды покрыли все девять групп; находки с вердиктом
  «опровергнуто»/«неточно» возвращены авторам и исправлены (3 снято,
  9 уточнено);
- [x] `FULL.md` + `backlog.csv` собраны и сверены с фактическим прогоном.

Проверка валидатора — первое действие волны 1 (одна минута):
`python analysis/parity/validate.py` должен ответить «нет файлов».
