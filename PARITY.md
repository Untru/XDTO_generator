# Паритет с исходным генератором

Аудит: что из `metadata_tools` (`Core/xdto_matrix.py`, `template_object.py`,
`template_configuration.py`, `external_files.py`, `template/*.json`) перенесено
в `xgen`, что перенесено частично и что ещё не перенесено.

Статусы: **да** — работает, **частично** — работает уже, **нет** — потеряно.

---

## 1. Почему «пул ссылок» выглядел непокрытым

В `matrix_rules.json` пул был всегда: `refPool` — 22 вида адресатов,
`refTargets` — 24 свойства. Исходный генератор использовал его дважды:

1. `_context(...)` передавал `refTargets`/`refPool` в `Context` — отсюда
   значения ссылочных свойств;
2. `helper_specs(...)` создавал **адресатов** этих ссылок
   (`Catalog.Справочник_UpdateDBCfg` и т.д.) из `template/update_dbcfg.json`.

При переносе осталось только (1), причём в `cases/variants.context` — а
`coverage` строил `Context(objects=[])` без пула, поэтому все ссылочные
свойства попадали в «нужен пул». Данные (2) вообще не были перенесены:
имена в `refPool` указывали в пустоту.

Сейчас:

* `coverage` строит контекст через `variants.context` — **0** свойств
  «нужен пул»;
* `data/templates/update_dbcfg.json` перенесён, `xgen/cases/helpers.py`
  собирает **32** служебных объекта;
* страж `tests/test_parity.py` проверяет, что **каждая** ссылка `refPool`
  разрешается в служебный объект.

---

## 2. Ключи `matrix_rules.json`

| Ключ | Статус | Где |
|---|---|---|
| `excludedProperties`, `excludedByKind` | да | `values.testable` |
| `maxValuesPerProperty`, `maxValuesByKind`, `maxValuesByProperty` | да | `variants.limit_for` |
| `propertyValues`, `propertyValuesByKind` | да | `variants.explicit_values` |
| `requiredValues` | да | `variants._domain` |
| `requiredProperties` | да (восстановлено) | `variants._domain` |
| `typeDescriptions` | да (восстановлено) | `variants._domain` |
| `propertyCompanions`, `propertyDependencies` | да, два прохода | `variants.expand_companions` |
| `refPool`, `refTargets` | да | `variants.context` + `coverage` |
| `fieldNames`, `choiceParameterName` | да | `values.Context` |
| `choiceParameterDataPath` | частично: передаётся в контекст, провайдер его не читает | `values._choice_parameters` |
| `minimalChildren` | да (восстановлено) | `variants._minimal_children` |
| `standardAttributeExclusions` | да (восстановлено) | `variants._standard_attributes` |
| `excludedChildByKind` | да (восстановлено) | `cases/children.specs` |
| `selfPaths` | частично: `AddressingAttribute`; `Template` требует файла тела | `variants._self_states` |
| `standardAttributePropertyExclusions` | нет | — |
| `formSets`, `formExtendedPresentationKinds` | нет | — |
| `nestedChains` | нет | — |
| `flagBlocks` | нет | — |
| `predefinedFields` | нет | — |
| `marker` | да | `update_dbcfg.json`, `identity` |

---

## 3. Генераторы вариантов

| Исходник | Что делает | Статус |
|---|---|---|
| `variant_specs` (свойства объекта) | база + варианты по свойствам | да |
| `child_variants` | свойства реквизитов, измерений, ресурсов, ТЧ, полей | да, включено в `generate.matrix` (`_child_matrix`) |
| `_present` | только свойства со слотом в шаблоне | да (было потеряно; именно из-за этого падали `CommonModule.Client` и `StyleItem`) |
| `_values` | приоритет правил над доменом | да, включая `StyleItem` (было падение на tuple) |
| `_objects_for_property` | значения от имени конкретного варианта | частично: `FieldList`/`MDObjectRef`/`MDListType` пересчитываются от имени кейса |
| `_apply_dependencies` | компаньоны в два прохода | да |
| `_drop_standard_attributes` | убрать недопустимые стандартные реквизиты | да |
| `_minimal` | дети, без которых вид не грузится | да (база и варианты) |
| `_form_for_property` | своя форма для `Default*Form` | нет |
| `tabular_section_attribute_variants` | свойства реквизитов ТЧ | да (`cases/nested.py`) |
| `standard_variants` | свойства стандартных реквизитов | да (`cases/standard.py`) |
| `standard_ts_variants` | свойства стандартных ТЧ и их реквизитов | да (`cases/standard.py`) |
| `nested_child_variants` | `URLTemplate.Method`, `Operation.Parameter` | да (`cases/nested.py`) |
| `eds_children_variants` | EDS: таблицы, кубы, функции, пути полей | да (`cases/eds.py`) |
| `predefined_variants` | предопределённые элементы справочника | да (`cases/predefined.py`) |
| `flag_variants` | пары «блок включён/выключен» | да (`cases/blocks.py`) |

---

## 4. Сборка и данные

| Исходник | Статус |
|---|---|
| `template_render` (шаблоны, partials, uuid) | да, `xgen/render.py` |
| `xdto_model` / `res_bundle` | да, `xgen/model` |
| `xdto_props` (домены, запись XML) | да, `values` + `xmlwrite` (+ новые провайдеры) |
| `external_files` (модули, справка, права, WSDL, форма) | да, `bodies/files.py` |
| `template_configuration.build_configuration` | да, но без `commandGroups` |
| `template_object._data` (формы, макеты, команды, urlTemplates, каналы, операции) | частично: шаблоны есть, автоматического разворачивания коротких описаний не было; добавлен `cases/expand.py` для служебных объектов |
| `_build_eds_children` | да: вложенные `Tables/`, `Cubes/…/DimensionTables/` как `extra_files` |
| `_command_groups` | нет |
| `helper_specs` | да (восстановлено), `cases/helpers.py` |
| `verify_xdto_matrix` (сверка вход↔экспорт) | заменено более сильным `verify/round_trip.py` (экспорт1↔экспорт2), нормализации платформы не нужны |
| `gen_matrix_all` (одна конфигурация, все виды + helpers) | да: `gen combine` (метаданные + формы + helpers); `limit=1` загружается DESIGNER |

Данные:

| Файл | Статус |
|---|---|
| `matrix_rules.json` | да |
| `style_values.json` | да |
| `update_dbcfg.json` | да (восстановлен) |
| `examples/*.json` (базовые спецификации) | нет: наши базы строятся из дефолтов платформы |

---

## 5. Что исправлено этим аудитом

| Дефект | Причина | Проверка |
|---|---|---|
| `coverage`: 53 «нужен пул» при полном `refPool` | контекст без пула | 0 в отчёте |
| `StyleItem` падал: `'tuple' object has no attribute 'get'` | не разбирался `(type, value)` | все 49 видов собираются |
| `CommonModule.Client`: «свойства нет в шаблоне» | не было фильтра `_present` | то же |
| `gen build` падал на регистрах, картинах, макетах | строгая ошибка вместо пропуска необязательных тел | 8 видов собираются |
| ссылки `refPool` вели в пустоту | не перенесён `update_dbcfg.json` + `helper_specs` | `test_ref_pool_is_resolvable` |
| нет детей у регистров | `minimalChildren` не применялся | база матрицы содержит ресурс |
| `Turnovers` с `RecordType` | `standardAttributeExclusions` | фильтр стандартных реквизитов |
| у детей не было ссылочных значений | контекст без `refTargets`/`refPool` | `cases/children.specs` |
| в манифесте матрицы не было записей вариант→свойство | потерян формат исходника | поле `entries` |
| `cf build_folder`/`detect_fmt...` падали с `NameError` | в `cf/write.py` не импортированы `read_folder`/`_try_inflate` | распаковка→сборка `.cf`, платформа даёт ту же XML |
| EDS-поля без `NameInDataSource` | `_field` не заполнял служебное имя | `test_layers`, DESIGNER грузит EDS |
| `RecorderSubordinate` без регистратора | помощники получали только имена, не `overrides` | `test_helpers`, `gen combine` |
| `MainAddressingAttribute` с пустым ребёнком | двойная обёртка `selfPaths` | `gen combine` грузится |
| дубли `StyleItem` | один цвет для Color/Font/Border | `StyleItem` 196/196 уникальных |
| одинаковые `RootURL`/`DescriptorFileName` | статический дефолт на все варианты | вывод из имени объекта |
| манифест: `variants` был числом | старые потребители ждут список | `variants` — список + `count` |

**Полный набор.** `gen combine` (10 158 метаданных + 1 891 форма +
32 служебных = 12 081 объект) прошёл DESIGNER-круги
`import → export X1 → import X1 → export X2`: 17 157 файлов,
`only_left=0`, `only_right=0`, `different=0`.

**CF: что считается доказательством.** Побайтовое совпадение с `.cf`
платформы не требуется: платформа сжимает по-своему и оставляет свободное
место (80 781 → 14 413 байт на одном и том же дереве). Требование:
`parse(rebuild) == parse(source)` и платформа, загрузив наш `.cf`, выгружает
тот же XML. Оба факта закреплены `tests/test_cf.py` на закоммиченном
`tests/data/set.cf`.

Измерено сейчас (8.3.27.2214): 60 видов в карте, 870 свойств,
823 с доменом, 31 структурное, 16 честных пробелов (нет слота),
0 «нужен пул», 0 «нет провайдера»; 49 дескрипторов дают 1868 вариантов
объектного уровня.

---

## 6. Приоритет восстановления

1. `standard_variants` + `standard_ts_variants` — стандартные реквизиты и ТЧ
   (в исходной матрице это 28+ вариантов на многих видах).
2. `tabular_section_attribute_variants` — второй уровень ТЧ.
3. `nestedChains` — `URLTemplate.Method`, `Operation.Parameter`.
4. `flagBlocks` и `predefined_variants` — пары и `Ext/Predefined.xml`.
5. `eds_children_variants` — 182 варианта и вложенные каталоги.
6. `formSets` — ссылки на собственные формы (нужны объявленные формы).
7. `commandGroups`, `_data` для форм/макетов/команд в составе объекта.
8. `combine` — все виды, дети и тела в одну конфигурацию + два круга.

Правило на будущее: новая возможность считается перенесённой только тогда,
когда она есть в `CAPABILITIES.md`, покрыта тестом и (для правил) проверена
стражем `test_parity.py`.
