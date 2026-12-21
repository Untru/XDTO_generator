# RED — красная команда аудита паритета

Проверка отчётов G1…G7 по исходникам обоих проектов. Задача — не пересказ,
а вердикт с цитатой `file:line` на каждую проверенную находку.

---

## §0. Метод

**Выборка.** Все находки G1…G7 с `impact != "P0"` (211 находок минус 2 P0 =
209), отсортированы по `id` (лексикографически), затем

```python
ids = sorted(ids)
k = max(3, math.ceil(0.1 * len(ids)))          # = 21
sample = random.Random(20261202).sample(ids, k)
```

* seed: **20261202**
* `len(ids)` = 209, `k` = **21**
* выборка (порядок — как вернул `sample`):
  `G2-018, G6-005, G3-021, G1-003, G7-002, G2-009, G5-003, G3-001, G5-013,
  G3-019, G4-030, G5-016, G1-010, G3-027, G6-016, G2-014, G2-015, G1-020,
  G5-017, G1-018, G6-024`
* P0 проверены все: `G3-016`, `G4-017`.

Итого проверено **23** находки: 2 P0 + 21 из выборки.

**Что открыто.** 7 файлов `G<N>.json`; ~20 старых файлов (`Core/template_object.py`,
`Core/template_configuration.py`, `Core/xdto_matrix.py`, `Core/res_bundle.py`,
`Core/type_desc.py`, `Core/stub.py`, `Core/stub_content.py`, `Core/v8_container.py`,
`Core/scripts/gen_eds_matrix.py`, `gen_attribute_matrix.py`, `gen_matrix_all.py`,
`gen_kind_template.py`, `gen_enum_json.py`, `verify_xdto_matrix.py`,
`diff_catalog_properties.py`, `Core/tests/test_stub.py`,
`TestData/…/designer/2.20/v8.1c.ru-8.3-MDClasses.xsd`, `template/matrix_rules.json`,
`template/update_dbcfg.json`, `Core/data/enums.json`); ~22 наших модуля
(`xgen/generate.py`, `children.py`, `schema.py`, `values.py`, `coverage.py`,
`defaults_probe.py`, `cases/*.py`, `bodies/files.py`, `bodies/sheets.py`,
`cf/write.py`, `verify/round_trip.py`, `commands/combine.py`, `model/res.py`);
5 тестов + прогон `pytest` по 6 файлам (62 passed, 0 skipped); 7 нормативных
документов (`PARITY_PLAN.md`, `README.md`, `ARCHITECTURE.md`, `GOAL.md`,
`DEFAULTS.md`, `TEMPLATES.md`, `PARITY.md`); 48 JSON умолчаний просканированы
скриптом, 49 дескрипторов видов — скриптом.

**Важно про дерево.** HEAD = `cf722ef`; в рабочем дереве есть незакоммиченные
правки `xgen/cases/eds.py`, `xgen/cases/helpers.py`, `xgen/commands/combine.py`,
`xgen/generate.py`, `analysis/parity/G1.json`, `G6.json`. Проверка шла по
рабочему дереву (оно новее отчётов), расхождения отмечены отдельно.

---

## §1. P0 (проверены все)

| id | вердикт | доказательство | что делать |
|---|---|---|---|
| **G3-016** | **неточно** (факты о различиях верны, `impact: P0` не обоснован; `risks` противоречит коду) | Подтверждено: старый берёт порядок из XDTO и падает на неизвестном теге и на языке ≠ Русский — `Core/template_configuration.py:66-68,78-83,98-99`; наш порядок из `data/schema/2.20.json`, сортировка без дедупа и без имени, неизвестный тег в конец, язык не проверяется — `xgen/generate.py:331-336,355`. Но **ни одна из этих разниц не ломает загрузку**: порядок видов берётся из того же XSD-типа `ConfigurationChildObjects` (`data/schema/2.20.json` → 48 элементов, `xgen/schema.py:kind_child_order`). Прямо опровергнуто в `risks`: «при отсутствии data/schema/<версия>.json … наш собирает молча» — `xgen/generate.py:324-327` бросает `GenerateError("нет схемы выгрузки …")`, то есть падает так же, как старый. | Перевести в **P1** (нарушено правило ARCHITECTURE §3 «тихие подстановки» — `generate.py:334`), убрать ложный пункт про `risks`. Настоящий P0-риск, которого в evidence нет: `sorted(objects, …)` без `set()` (`generate.py:334`) при повторе пары `(kind, name)` даёт **дубль декларации** в `Configuration.xml` — старый дедуплицировал (`template_configuration.py:82`). Нужен тест «дубль декларации → ошибка» и проверка языка. |
| **G4-017** | **опровергнуто** | EDS-путь **строится реально**, а не через `refs_for`: `xgen/cases/eds.py:203-213` — для `EDS_PATH_PROPS` и `Table`/`Cube.DimensionTable` значение заменяется на `"ExternalDataSource.<eds>.Table.Table_1.Field.Field_1"` (и на `…Cube…DimensionTable…`), `values.field(path)` для `KeyFields/InputByString/DataLockFields`. `ScheduleLink` **имеет отдельный провайдер**: `xgen/values.py:387-389` → `InformationRegister.РегистрСведений_UpdateDBCfg.Dimension.Измерение_UpdateDBCfg`, и это измерение реально создаётся (`data/templates/update_dbcfg.json` → `helperFields.InformationRegister.dimensions[0].name = "Измерение_UpdateDBCfg"`). `Context.refs_for` (`values.py:115-129`) для этих свойств не вызывается. | Удалить. Остаточный настоящий дефект (не P0 и не то, что заявлено): домен `EDS_PATH_PROPS` — два заглушечных значения (`eds.py:128-129`), после подстановки пути оба варианта пишут **одинаковый** XML, то есть пара «отличается одним свойством» формально, а фактически дубль; это надо оформить отдельной находкой P2. |

---

## §2. Выборка P1/P2

| id | вердикт | доказательство | что делать |
|---|---|---|---|
| G1-003 | **подтверждено** | `Core/res_bundle.py` и `xgen/model/res.py` совпадают побайтово, кроме строки docstring 14 (diff: 5 строк вывода, 469 = 469). Тест `tests/test_model.py:68` (`ResFormat`) исполняется (прогон: 62 passed, 0 skipped), но проверяет только ошибки формата (`:69-75`); полное чтение — `RealPlatform::test_resource_bundle_has_model` (`:90`) под `skipUnless(platform.candidates())`. | `platform_proof: true` без артефакта — §3. Добавить тест «прочитанный бандл даёт известные ключи», а не только негативные. |
| G1-010 | **подтверждено** | `Core/type_desc.py:18-85` (формы `S/N/B/D/#/U/L`, `Pattern`, вложенный составной); потребители — `Core/extract.py:17,230`, `Core/node_fields.py:34,198,245`, т.е. CF-слой. `not_applicable` + `skip` с `reason` соответствует GOAL §9 «Конвертер `.cf ↔ XML` — не цель». | Оставить. |
| G1-018 | **подтверждено** | `TestData/…/designer/2.20/v8.1c.ru-8.3-MDClasses.xsd:884-885` (`CommonModuleProperties` → `<xs:choice>`), `:1007-1008` (`ConfigurationProperties` → `<xs:choice>`; внутри **80** `<xs:element>`). `xgen/schema.py:32-49` читает только `<sequence>`/`<extension>` → в `data/schema/2.20.json` `types.ConfigurationProperties.elements = []` и `kind_property_order(doc,"Configuration") = []` (проверено). | Оставить (P2, строка refD). Хорошо бы числом: 80 потерянных элементов у `Configuration`. |
| G1-020 | **подтверждено** | `Core/scripts/gen_enum_json.py:29-31` (`DEFAULT_OUT = Core/data/enums.json`), файл существует: 180 981 Б, `enums` = **474** записи; читателей нет — `enums.json` встречается только в самом генераторе и в `docs/*.md`. GOAL §2 п.2 запрещает чтение EDT. | Оставить. |
| G2-009 | **опровергнуто** | Фильтр есть: `xgen/cases/eds.py:121-125` — `excluded = set((rules.get("excludedChildByKind") or {}).get("ExternalDataSource", {}).get(model_kind, []))` и `if prop.name in excluded … continue`. Данные одинаковы: `excludedChildByKind.ExternalDataSource` = `{"Field": ["AllowNull"], "Table": ["TableDataType"]}` и в старом, и в нашем `matrix_rules.json` (проверено скриптом). Семантика ключа та же, что у старого `_filter_props` (`Core/xdto_matrix.py:617-621`). | Удалить находку; при желании оставить как регресс-тест `test_table_data_type_is_not_tested`. |
| G2-014 | **опровергнуто** | Модуль существует и подключён: `xgen/cases/blocks.py:12-36` (`for block in (rules.get("flagBlocks") or {}).get(kind, [])`, пары `False/True`, `identity.variant`), вызов — `xgen/cases/variants.py:305-308`. Ключ `flagBlocks` в данных есть (`data/templates/matrix_rules.json:761`), `RULES.md:21,63` описывают его как отложенный — документ отстал от кода. | Удалить `G2-014` **и** `G4-015` (дубль), заменив находкой P2 «нет `tests/test_blocks.py`» (теста действительно нет). |
| G2-015 | **неточно** | Суть верна (`xgen/cases/predefined.py:14-41`, `xgen/generate.py:172-176` рендерит `Ext/Predefined.xml`, `variants.py:307` подключает), но **две ошибки evidence**: (а) строки — `generate.py:172-176`, не `165-169`; (б) «тест» `tests/test_generate.py:94-99` **явно выкидывает** варианты `Predefined` из проверки (`if not (pair[0].get("property") or "").startswith("Predefined")`), то есть `ported` ничем, кроме кода, не доказан. | Статус → **partial** (как в `G4-023`), тест `tests/test_predefined.py` на `Ext/Predefined.xml` и `isFolder=true/false`. |
| G2-018 | **подтверждено** | `Core/xdto_matrix.py:122-124`: `if len(values) >= 2: return values; return []`; у нас `xgen/cases/variants.py:325-327`: «Одно состояние — тоже вариант (явное значение, `limit=1`, узкий домен)». Тест `tests/test_variants.py:63-74` есть, но проверяет только домены из двух значений, то есть правило «одно значение — вариант» не покрыто. | Оставить `decide`; добавить тест на домен из одного значения. |
| G3-001 | **неточно** | `expand.CHILD_KINDS` действительно без `tables/cubes/dimensionTables/urlTemplates/operations` (`xgen/cases/expand.py:24-37`), но эти коллекции живут на другом уровне: `xgen/generate.py:19-26` (`LIST_KEYS`), и строятся явно — `cases/eds.py:89,191`, `cases/nested.py:149,166`. Про «`nameInDataSource` и `references` не ставятся» — вводит в заблуждение: `nameInDataSource` пишется там, где есть слот в шаблоне (`cases/eds.py:44-50,87`), `references` для графы журнала — `xgen/children.py:108-111`, а слот `nameInDataSource` есть только в шаблонах EDS (проверено по `data/templates/**/*.xml`). Потеря возможности не доказана. | Переписать как P2 «expand не умеет вложенные коллекции в коротком описании ребёнка», убрать утверждение о `nameInDataSource`/`references`. |
| G3-019 | **неточно** | `Core/scripts/gen_kind_template.py:331-448` — сборка шаблона из эталонного дампа; `TEMPLATES.md` §4.1 — «127 файлов, 968 литеральных листьев»; правило нарушено (`GOAL.md` §2 п.6, `TEMPLATES.md` §2 п.1). Но число устарело: в дереве **128** `*_template.xml` (`git ls-files` = 128), т.е. 127 — ошибка документа, перенесённая в evidence. | Исправить число (128/пересчёт листьев), иначе в `FULL.md` уедет неверная метрика. |
| G3-021 | **неточно** | Вывод префиксов верен: `xgen/children.py:44-48` даёт `"<Kind>TabularSection"`/`"<Kind>TabularSectionRow"`, и все 49 дескрипторов с непустым `tabularSectionPrefixes` содержат ровно эти значения (проверено скриптом). Но «поля … **не читаются ни одной стороной**» ложно: `tabularSectionPrefixes` читает старый — `Core/template_object.py:418-420`. `unsupportedChildren` только пишется генератором (`gen_kind_template.py:520,565`) и не читается никем — это верно. | Исправить evidence: читает старый, не читаем мы → это и есть потеря (data). |
| G3-027 | **подтверждено** | `Core/scripts/gen_matrix_all.py:69-106`: обход видов, `failed` со списком ошибок по видам, `manifest(specs)` + `_manifest.json`; у нас `xgen/commands/combine.py:49-121`: нет сбора `failed`, в манифесте только счётчики (`objects/metadata/forms/helpers/extra_files/version/form_limit`), числа вариантов и записей нет; `tests/test_combine.py` в дереве отсутствует. | Оставить `partial`; добавить `failed[]` в манифест и тест. |
| G4-030 | **подтверждено** | `PARITY.md:79` «`standard_ts_variants` … нет»; код: `xgen/cases/standard.py:88-144` (`tabular_section_variants`), подключено — `xgen/cases/variants.py:303-304`. Число «637 вариантов» не проверить без XDTO-модели. | Расширить находку на все 7 устаревших строк (`PARITY.md:76-83`: `_form_for_property` уже есть в `G2-021`, `flag_variants` — блоки есть), иначе после правки строки 79 документ всё равно врёт в 6 местах. |
| G5-003 | **подтверждено** (в главном) | `xgen/coverage.py:129-132` берёт `files.PRODUCERS`, а `:170-173` засчитывает `Predefined/AdditionalIndexes/Content/Recalculation` безусловно; `PRODUCERS` = `Help, Rights, WSDefinition, Form` (`xgen/bodies/files.py:101-106`). Список тел действительно зашит в коде (`coverage.py:171-172`) — нарушение «данные вместо ветвлений». Числа «19 ячеек (14/4/1)» без XDTO-модели не проверить. | Оставить; числа либо приложить артефактом, либо снять. |
| G5-013 | **подтверждено** | `Core/template_object.py:549-554` — `for command in data["commands"]: … Commands/<Имя>/Ext/CommandModule.bsl`; в `xgen/` слово `CommandModule` не встречается (grep = 0), команда рендерится inline (`xgen/children.py:112-116`). | Оставить. |
| G5-016 | **подтверждено** | `Core/stub.py:45-81` (`epf_types_to_cf`: `v8_container.parse_file` → `parse_copyinfo_text` → `_generate_stubs` → `assemble_config` → `CffFileConfigSink`); тест `Core/tests/test_stub.py:99-107` есть, но `skipif(not (HAS_EPF and os.path.isfile(V8UNPACK)))`. CF — не наша цель (GOAL §9). | Оставить. |
| G5-017 | **подтверждено** | Структура старого файла ровно по ссылкам: `Core/stub_content.py:87` `_ATTR_LIKE`, `:149` `_TS_WRAPPERS`, `:268` `_NODE_BUILDERS`, `:352` `apply_content`, `:560` `external_data_source_trees`; CF-слоя контента у нас нет (в `xgen/cf/` только `container.py`, `write.py`, `tree.py`). | Оставить. |
| G6-005 | **подтверждено** | Старый: `Core/scripts/verify_xdto_matrix.py:124-126` (`sort_item_runs`), `:190-199` (`normalize_configuration`), `:255-257` (корзина `order_only`); наш `xgen/verify/round_trip.py:30-32` (`compare_trees` — побайтовое сравнение файлов) и `:136-137` (сразу `RoundTripError`, корзин нет). «В отчёте 1 такой файл» — проверить нечем (артефакта в репозитории нет). `tests/test_round_trip.py` отсутствует. | Оставить `decide`; убрать несуществующий тест или помечить «предлагается». |
| G6-016 | **подтверждено** (точно по числам) | Просканированы все 48 `data/defaults/kinds/*.json`: **9** файлов с `source: "reference matrix: TEST123/МатрицаВсе2"` и `authoritative: false` (AccumulationRegister, BusinessProcess, ChartOfCalculationTypes, ChartOfCharacteristicTypes, EventSubscription, ExchangePlan, Role, ScheduledJob, Task) + **6** с `source.platform_version == "bin"` (ChartOfAccounts, Constant, Document, Enum, Subsystem, WebSocketClient) = **15 из 48**. Числа свойств совпали: 11 / 36 / 2 / 7. Правило нарушено: `DEFAULTS.md` §6 п.5 «Ни одно умолчание не скопировано из чужой конфигурации: только прогон». | Оставить P1. |
| G6-024 | **подтверждено** | `Core/scripts/diff_catalog_properties.py:48-91` — `MATRIX` из **42** кортежей свойств; `:151-170` `cycle` (LoadConfigFromFiles → DumpCfg → unpack), `:188-208` `diff`, `:211-292` `main`. В `xgen/` дифференциального зонда нет. | Оставить `decide`, но `target: "analysis/slots"` — не модуль и не описан в ARCHITECTURE §1; заменить на `xgen/platform/` + `data/slots/*.json` либо прямо указать «разовый анализ, вне пакета». |
| G7-002 | **неточно** | Копия подтверждена: `xgen/cf/write.py:43-47` и `Core/v8_container.py:388-392` совпадают дословно (`raw-deflate level 9, memLevel 8`, те же имена и докстроки), состав функций 1:1 (`write.py:43,50,60,74,84,103,133,159,179,191,201,207,212` ↔ `v8_container.py:388,395,405,419,429,448,478,504,524,536,546,552,557`). Но `platform_proof: true` противоречит собственному `risks` («собранный нами `.cf` ни разу не загружался платформой»), а число «24 515 Б побайтово» не воспроизводится: файла `_no_dp.cf` в репозитории нет (есть только `tests/fixtures/set.cf`), тест `tests/test_cf.py:90-93` сравнивает **деревья**, не байты, а `:95-124` — платформенный и пропускается без фикстуры/платформы. | `platform_proof: false` либо приложить манифест прогона; находку оставить P1 (правило ARCHITECTURE §3 «копирование модуля целиком» нарушено — `ARCHITECTURE.md:48`). |

---

## §3. Систематические дефекты отчётов

1. **Отчёты устарели относительно HEAD `cf722ef`.** Написаны по состоянию до
   коммита, в котором появились `cases/blocks.py`, `commands/combine.py`.
   Отсюда ложные `missing`: **G2-014**, **G4-015** (`blocks.py` есть и
   подключён — `variants.py:305-308`). При этом `G3-027` уже ссылается на
   `combine.py`, то есть группы писали в разное время, и сводка смешает оба
   среза. Мера: перед `FULL.md` прогнать `codegraph`/grep по `new.path` из
   каждой `missing`.

2. **`status: ported` без теста, доказывающего возможность.**
   **G2-015** — единственный «тест» (`tests/test_generate.py:94-99`)
   отфильтровывает `Predefined`; **G1-003** — тест проверяет только ошибки
   формата (`tests/test_model.py:68-75`), полное чтение — платформенный тест;
   **G6-005** ссылается на `tests/test_round_trip.py`, которого нет.

3. **`platform_proof: true` без артефакта прогона в репозитории.**
   `ported`: **G1-001**, **G1-003**, **G4-024**, **G7-001**, **G7-002**;
   `replaced`: **G1-019**, **G3-033**, **G6-009**. Все прогоны лежат в `out/`,
   а `out/` в `.gitignore`; в индексе нет ни одного манифеста прогона
   (`git ls-files | grep proof` → только `xgen/proof/*.py`).
   Отдельно: `G2.md:583-593` описывает свои 7 предупреждений как
   «`ported` **без** `platform_proof`» — это и есть текст
   `validate.py:169-170`, а не подтверждение обратного; формулировка в §8
   отчёта G2 может быть прочитана наоборот.

4. **Ссылки на несуществующие тесты.** `tests/test_eds.py` (G4-017),
   `tests/test_combine.py` (G3-027), `tests/test_round_trip.py` (G6-005),
   `tests/test_blocks.py` (G2-014), `tests/test_predefined.py` (G4-023,
   как target). Из них «(предлагается)» помечен только `test_blocks.py`.
   В дереве: 29 тестовых файлов, ни одного из перечисленных.

5. **«Не читается ни одной стороной» при читающем старом коде.**
   **G3-021**: `tabularSectionPrefixes` читает `Core/template_object.py:420`.
   Тот же шаблон ошибки — в **G2-014** («ключ не читается, поиск по xgen — 0»),
   хотя `flagBlocks` читается `cases/blocks.py:15`.

6. **Числа скопированы из документов без пересчёта.** **G3-019**: «127
   шаблонов» из `TEMPLATES.md` §4.1 против **128** в дереве. **G4-030**:
   «637 вариантов» — без артефакта.

7. **`rules_check`/`risks` противоречат коду.** **G3-016** — «наш собирает
   молча», хотя `generate.py:324-327` бросает `GenerateError`;
   **G7-002** — `platform_proof: true` при `risks` «ни разу не загружался».

8. **`target` — не модуль.** `analysis/slots` у **G6-024** и **G4-010**;
   ARCHITECTURE §1 перечисляет слои `model/values/metadata/bodies/cases/platform/proof`,
   каталога `analysis/` в бюджетах нет (это артефакты, не код) — надо писать
   `data/slots/*.json` + разовый скрипт, иначе бюджет слоя проверить нечем.

9. **Дубли без дедупликации.** `validate.py:185` умеет ловить «дубль
   возможности», но в отчётах дубли остались: `G2-014`↔`G4-015`,
   `G2-015`↔`G4-023`, `G2-027`↔`G3-032`, `G5-014`↔`G3-008`,
   `G3-029`↔`G3-030` (разные аспекты, но capability почти совпадает).

---

## §4. Противоречия между группами

| пара | в чём расходятся | кто прав по коду |
|---|---|---|
| **G2-015** (ported) ↔ **G4-023** (partial) | одна и та же возможность `predefined_variants` (`Core/xdto_matrix.py:825-847`), один и тот же `new.path` — `xgen/cases/predefined.py` | **G4-023**. `partial` корректен: рендер есть (`generate.py:172-176`), но теста нет (`tests/test_predefined.py` отсутствует), а единственный «тест» в G2-015 сам исключает Predefined (`test_generate.py:98-99`). |
| **G2-027** (ported) ↔ **G3-032** (replaced) | `helper_specs` (`Core/template_object.py:44-92`) → `xgen/cases/helpers.py` одновременно `ported` и `replaced`, тесты у обоих (`tests/test_helpers.py`, `tests/test_parity.py`) | По §4 плана это **замена**: логика вынесена в данные `data/templates/update_dbcfg.json` + `_mode/_register_records` (`helpers.py:58-125`). `replaced` (G3-032) точнее; `ported` (G2-027) завышает. |
| **G2-014** ↔ **G4-015** | обе `missing`, обе с `target: xgen/cases/blocks.py` | Обе неверны: файл есть (`xgen/cases/blocks.py:1-36`), подключён (`variants.py:305-308`), данные на месте (`matrix_rules.json:761`). `G4-015` ещё и `impact: P2` при том же `old.path`/`symbol`. |
| **G2-007** (replaced) ↔ **G3-029** (missing) | `minimalChildren`: «есть» против «нет» | Оба правы **в своих точках**: в матрице `_minimal_children` работает (`variants.py:201-212`, `MINIMAL_BY_LIST:24-31`), а `gen config` детей не добавляет (`commands/gen.py:83-93`) — как и пишет G3-029. Противоречие кажущееся, но в `FULL.md` их надо свести в одну строку с оговоркой «матрица vs `gen config`». |
| **G3-021** ↔ **G3-002** | префиксы ТЧ: «не читаются ни одной стороной» (G3-021) против «генерируемые типы ТЧ и строки» (G3-002) | Старый префиксы читает (`template_object.py:420`), мы выводим из имени вида (`children.py:44-48`); фактические значения совпадают на всех 49 дескрипторах. Права суть G3-002, evidence G3-021 надо править. |
| **G1-018** ↔ **G3-016** | «порядка свойств `Configuration` в данных нет» (G1-018) против «порядок деклараций берём из `data/schema/2.20.json`» (G3-016) | Не противоречие, но легко прочитать как «схема пустая»: пуст **`ConfigurationProperties`** (`elements = []`), а **`ConfigurationChildObjects`** полон — 48 элементов. В `FULL.md` это надо развести: свойства — из XDTO/дефолтов, декларации — из XSD. |
| **G4-030** (P2, одна строка) ↔ фактическое состояние `PARITY.md` | документ врёт в 7 строках (`76-83`), а не в одной | Права констатация «документ объявляет отсутствующим реализованное», но находку надо расширить: `_form_for_property` есть (G2-021), `flag_variants` есть (blocks.py), `predefined` есть, `nested` есть (`cases/nested.py:75,178`), `eds` есть (`cases/eds.py`), `standard` есть (`cases/standard.py:36,88`). |

---

## §5. Что я не смог проверить и почему

1. **Числа, требующие XDTO-модели платформы** (её читают из `*_root.res`):
   «19 ячеек F4, из них 15 без продюсера, AdditionalIndexes 14 / Predefined 4
   / Content 1» (G5-003), «637 вариантов» (G4-030), «1091 `.res`, 4140 ключей»
   (G1-003), «182 варианта EDS» (G4-033). Модель без платформы не собрать,
   платформу я не запускал (тесты гонял только как `pytest`-набор по 6 файлам —
   62 passed, 0 skipped; отдельных платформенных сценариев не инициировал).
2. **Артефакты прогонов.** `out/` в `.gitignore`; байтовое равенство
   `.cf` (G7-002: 24 515 Б), «в отчёте 1 такой файл» (G6-005), манифесты
   `proof/` — в репозитории отсутствуют, поэтому `platform_proof: true`
   проверить нечем (см. §3 п.3).
3. **19 находок `direction: docs`.** Проверены: `G3-019`, `G4-030` (и по коду
   видно, что тот же дефект у `G4-029`, `G4-031`…`G4-034` — строки
   `PARITY.md:76-82`), `G7-024` (в `ARCHITECTURE.md:11-19` слоя `cf/` нет,
   хотя §4 ниже описывает CF — расхождение внутри документа есть).
   Не проверял по строкам: `G1-022` (`template/README.md` 1-395), `G2-031`,
   `G2-032`, `G3-018`, `G5-011`, `G5-019`, `G6-019`, `G6-021`, `G6-033`,
   `G7-022`, `G7-023`.
4. **Загрузка платформой.** Ни один вывод «платформа примет/отвергнет»
   (в т.ч. мой вывод про дубль декларации в G3-016) не проверен прогоном:
   это гипотезы по коду, их место — в `questions.md`, а не в `impact: P0`.

---

## §6. Итог

Проверено **23** находки: **подтверждено 14**, **неточно 6**,
**опровергнуто 3**, **не проверяемо 0** (доля подтверждённых — 61 %,
с учётом «неточно» — 87 % годных после правки evidence).

**Вернуть авторам на исправление:**

| id | что сделать |
|---|---|
| **G4-017** (P0, G4) | удалить: EDS-путь и `ScheduleLink` реализованы (`eds.py:203-213`, `values.py:387-389`); при желании оформить отдельную P2 про два одинаковых варианта (`eds.py:128-129`) |
| **G3-016** (P0, G3) | → P1, убрать ложный `risks`, добавить реальный риск «нет дедупликации деклараций» (`generate.py:334` против `template_configuration.py:82`) и тест на дубль |
| **G2-009** (P1, G2) | удалить: фильтр `excludedChildByKind` в `eds.py:121-125` есть |
| **G2-014** + **G4-015** (P2) | удалить: `cases/blocks.py` есть и подключён; заменить на «нет теста blocks» |
| **G2-015** (P2, G2) | `ported` → `partial`, исправить строки evidence, добавить `tests/test_predefined.py` |
| **G2-027** (G2) / **G3-032** (G3) | свести к одному статусу (`replaced`), убрать дубль |
| **G4-030** (P2, G4) | расширить на `PARITY.md:76-83` (7 устаревших строк) |
| **G3-021**, **G3-001**, **G3-019** (G3) | поправить evidence: «читает старый», «коллекции живут в `generate.LIST_KEYS`», «128 шаблонов» |
| **G7-002** (P1, G7) | `platform_proof: false` либо приложить манифест; зафиксировать нарушение ARCHITECTURE §3 как долг |
| **G6-005**, **G3-027**, **G4-017** | убрать/пометить «предлагается» несуществующие `test_round_trip.py`, `test_combine.py`, `test_eds.py` |
| **Сборщику `FULL.md`** | не переносить `platform_proof: true` без артефакта; развести `ConfigurationProperties` (пусто) и `ConfigurationChildObjects` (48); свести дубли по `validate.py:185` |

**Итоговая строка:** проверено 23, подтверждено 14, неточно 6, опровергнуто 3, не проверяемо 0.
