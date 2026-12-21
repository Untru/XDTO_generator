# Шаблоны XML-метаданных

Правила матрицы v2 и статус покрытия видов — `docs/xdto_matrix_v2.md`.

Пилот: **Document** — от каркаса объекта до тел формы, макета и модулей.
Шаблоны собирают **валидный объект целиком**: объявления метаданных
и тела (форма, макет, модули). Единственное, что остаётся снаружи, —
содержимое, которое нельзя сгенерировать из метаданных (`Help`, тексты
модулей, картинки).

Цель — заменить папки-доноры: собрать объект из шаблона + параметров,
а не копировать чужой XML и вычищать из него следы.

## Раскладка

```
template/
  README.md
  examples/
    document.json                         пример спецификации сборки
  Configuration_template.xml              корень дампа                -> Configuration.xml
  Languages/
    Language_template.xml                 язык (обязательный)         -> Languages\<Имя>.xml
  Documents/
    Document_template.xml                 каркас документа           -> Documents\<Имя>.xml
    Attribute_template.xml                реквизит документа          (inline)
    TabularSection_template.xml           табличная часть             (inline)
    TabularSectionAttribute_template.xml  реквизит ТЧ                 (inline в ТЧ)
    StandardAttribute_template.xml        стандартный реквизит        (inline)
    Characteristics_template.xml          характеристика документа    (inline)
    Command_template.xml                  команда                     (inline)

    Form_template.xml                     объявление формы            -> Documents\<Имя>\Forms\<Имя>.xml
    Template_template.xml                 объявление макета           -> Documents\<Имя>\Templates\<Имя>.xml

    Assets/
      Form_Object.xml                     тело основной формы         -> Documents\<Имя>\Forms\<ИмяФормы>\Ext\Form.xml
      Form_Choice.xml                     тело формы выбора           -> то же
      Form_List.xml                       тело формы списка           -> то же
      Template_Spreadsheet.xml            тело макета                 -> Documents\<Имя>\Templates\<ИмяМакета>\Ext\Template.xml

  CommandGroups/
    CommandGroup_template.xml             группа команд               -> CommandGroups\<Имя>.xml
```

`Assets/` — готовые файлы платформы. Они **копируются как есть**, а не
рендерятся: это тела, а не метаданные. Единственная подстановка —
`{{document.name}}` в трёх формах (ссылка на тип объекта:
`cfg:DocumentObject.<Имя>` и `MainTable Document.<Имя>`).

## Фрагменты видов

Для каждого вида `gen_kind_template.py` генерирует свои фрагменты:

```
<Kind>Attribute_template.xml              реквизит
<Kind>TabularSection_template.xml         табличная часть
<Kind>TabularSectionAttribute_template.xml реквизит ТЧ
<Kind>Dimension_template.xml              измерение (регистры)
<Kind>Resource_template.xml               ресурс (регистры)
<Kind>StandardAttribute_template.xml      стандартный реквизит
<Kind>.json                               дескриптор вида
```

Общие фрагменты: `Command_template.xml`, `Form_template.xml`,
`Template_template.xml`.

`StandardAttributes` не пишется в шаблон целиком: блок заменяется циклом
`{{#each <ctx>.standardAttributes}}`, а запись стандартного реквизита
лежит в отдельном файле и подставляет `name` и `fillChecking`.

## Модули и справка

Тела модулей и справки файлами не хранятся: их генерирует
`Core/external_files.py` по XDTO-модели. В модели внешние свойства имеют
тип `readable:ExternalProperty`; для `Document` это `ObjectModule`,
`ManagerModule`, `Help`, `AdditionalIndexes`.

| Свойство | Файл | Первая строка |
|---|---|---|
| `ObjectModule` | `Ext\ObjectModule.bsl` | `// ObjectModule - Document.<Имя>` |
| `ManagerModule` | `Ext\ManagerModule.bsl` | `// ManagerModule - Document.<Имя>` |
| `Help` | `Ext\Help.xml` + `Ext\Help\ru.html` | `// Help - Document.<Имя>` |
| форма объекта | `Forms\<Форма>\Ext\Form\Module.bsl` | `// FormModule - Document.<Имя>.Form.<Форма>` |
| команда | `Commands\<Команда>\Ext\CommandModule.bsl` | `// CommandModule - Document.<Имя>.Command.<Команда>` |

Правила:

- имя файла модуля = имя свойства из XDTO (`<Свойство>.bsl`);
- в маркере только английские имена из XDTO: `<Свойство> - <Вид>.<Имя>`;
- `AdditionalIndexes`, `Form`, `Template` и прочие внешние свойства
  пропускаются — у них не текстовое содержимое;
- `Help.xml` — форма из `xcf/extrnprops` (`<Help><Page>ru</Page></Help>`).

Модули объекта/менеджера и справка включаются всегда; в спецификации их
можно отключить: `"modules": false`, `"help": false`.

Фрагменты (`Attribute`, `TabularSection`, `TabularSectionAttribute`,
`StandardAttribute`, `Characteristics`, `Command`) — **без** обёртки
`<MetaDataObject>`, **без** `<?xml ...?>` и **без** ведущего отступа:
рендерер сам выравнивает их по месту вставки. XML-декларация внутри
фрагмента недопустима — она оказалась бы посреди документа.

Полные файлы (`Document`, `Form`, `Template`, `CommandGroup`) начинаются
с `<?xml version="1.0" encoding="UTF-8"?>` и самостоятельны.

## Сборка

| Модуль | Что делает |
|---|---|
| `Core/template_render.py` | рендерер: `{{...}}`, `{{#each}}`, `{{#if}}`, `{{> ...}}`, `det_uuid()` |
| `Core/template_configuration.py` | корень дампа: `Configuration.xml` + `Language` |
| `Core/template_document.py` | сборка `Document`: рендер + asset'ы |
| `Core/scripts/build_document_from_template.py` | CLI |
| `Core/tests/test_template_render.py` | тесты рендерера и сборщика |

```bash
python Core/scripts/build_document_from_template.py \
    --spec template/examples/document.json \
    --dst  TestData/TEST123/СборкаИзШаблона
```

Сборка независимая: `--dst` — **новый** каталог, базовая конфигурация не
копируется. Пишется ровно это:

- `Configuration.xml` — из `Configuration_template.xml`;
- `Languages\<Имя>.xml` — обязательный объект;
- `Documents\<Имя>.xml` (реквизиты, ТЧ и команды — inline);
- `Documents\<Имя>\Forms\...`, `Templates\...`, `Commands\...`;
- `CommandGroups\<Имя>.xml`.

`ConfigDumpInfo.xml` **не пишется**: он нужен платформе только для
частичной загрузки и создаётся при `DumpConfigToFiles`.

Порядок деклараций в `Configuration.xml` берётся из XDTO-модели
платформы (`ConfigurationChildObjects`), а не из константы — тем же
способом, что и в `gen_xdto_matrix`:

```bash
--xdto-bin "C:\Program Files\1cv8\8.3.27.2214\bin"   # по умолчанию
--xdto-dir <каталог выгрузки backend_root/model.xdto, ...>
```

Этот порядок 1С проверяет при загрузке: вставка `<Document>` не на своё
место даёт «Ошибка XDTO в файле Configuration.xml».

Спецификация (JSON, пример — `template/examples/document.json`):

| Ключ | Значение |
|---|---|
| `name`, `synonym` | имя и синоним документа |
| `attributes` | `{name, length, type, synonym, choiceParameterLinks}` |
| `tabularSections` | `{name, attributes, standardAttributes}` |
| `forms` | `{name, kind: object|choice|list, module}` |
| `templates` | `{name, templateType, body}` |
| `commands`, `commandGroups` | команда без группы не проходит проверку платформы |
| `inputByString`, `basedOn`, `registerRecords`, `dataLockFields` | ссылки |
| `defaultObjectForm`, `defaultListForm`, `defaultChoiceForm` | по умолчанию берутся из `forms` |

`uuid`, `TypeId`, `ValueId` генерируются через `det_uuid(kind, name, role)`:
повторная сборка того же объекта даёт тот же XML.

Проверка: `LoadConfigFromFiles` -> `UpdateDBCfg` -> `DumpConfigToFiles`.
Собранные `Configuration.xml` и документ совпадают со свежим дампом
платформы (кроме BOM).

## Синтаксис подстановок

| Конструкция | Значение |
|---|---|
| `{{document.name}}` | скалярное значение по пути |
| `{{this}}` | текущий элемент внутри `{{#each}}` |
| `{{this.name}}` | поле текущего объекта внутри `{{#each}}` |
| `{{#each document.attributes}} ... {{/each}}` | повтор блока для каждого элемента списка |
| `{{#if document.standardAttributes}} ... {{/if}}` | блок только если значение непустое |
| `{{{attribute.type}}}` | XML-фрагмент без экранирования |
| `{{> Attribute_template.xml}}` | вставка фрагмента (текущий контекст сохраняется) |

При включении фрагмента текущий элемент списка привязывается к корневому
имени фрагмента: внутри `{{#each document.attributes}}` элемент доступен
как `attribute.*`, внутри `{{#each tabularSection.attributes}}` — как
`tabularSectionAttribute.*`. Имя корня — первый placeholder в файле.

Правила рендера (обязательны для будущего рендерера, без них round-trip
не совпадёт с дампом платформы):

1. **Пустое значение** → элемент становится самозакрывающимся:
   `<Numerator>{{document.numerator}}</Numerator>` при пустом значении
   даёт `<Numerator/>`, а не `<Numerator></Numerator>`.
2. **Пустой список** → контейнер тоже самозакрывается
   (`<InputByString/>`, `<RegisterRecords/>`, `<ChoiceParameterLinks/>`).
3. **Пустой `{{#if}}`** → весь блок, включая контейнер, не пишется
   (`<StandardAttributes>` у документа без явных стандартных реквизитов).
4. Строки директив (`{{#each}}`, `{{/each}}`, `{{#if}}`, `{{/if}}`,
   `{{> ...}}`) занимают отдельную строку и в результат не попадают —
   иначе в XML появятся лишние пустые строки.
5. Одинарные `{{...}}` экранируются как XML (`&`, `<`, `>`, `"`).
   Тройные `{{{...}}}` вставляются как есть — только для готовых
   XML-фрагментов (`attribute.type`, `tabularSectionAttribute.type`,
   `command.commandParameterType`).
6. **Комментарии шаблона в результат не переносятся** — иначе дамп
   платформы и рендер не совпадут.

## Подстановки: документ

| Placeholder | Что подставляется |
|---|---|
| `document.uuid` | UUID объекта (`<Document uuid="...">`) |
| `document.name` | имя документа |
| `document.synonym` | список `{lang, content}` |
| `document.generatedTypes` | 5 записей `{name, category, typeId, valueId}` |
| `document.numerator` | `DocumentNumerator.<Имя>` или пусто |
| `document.standardAttributes` | список стандартных реквизитов |
| `document.characteristics` | список характеристик |
| `document.basedOn` | список ссылок `Catalog.<Имя>` и т.п. |
| `document.inputByString` | список путей полей |
| `document.defaultObjectForm` | `Document.<Имя>.Form.<Форма>` или пусто |
| `document.defaultListForm` | то же |
| `document.defaultChoiceForm` | то же |
| `document.auxiliaryObjectForm` | то же |
| `document.auxiliaryListForm` | то же |
| `document.auxiliaryChoiceForm` | то же |
| `document.registerRecords` | список `AccumulationRegister.<Имя>` и т.п. |
| `document.dataLockFields` | список путей полей |
| `document.attributes` | список реквизитов -> `Attribute_template.xml` |
| `document.forms` | список `{name}` -> `<Form>Имя</Form>` |
| `document.tabularSections` | список ТЧ -> `TabularSection_template.xml` |
| `document.templates` | список `{name}` -> `<Template>Имя</Template>` |
| `document.commands` | список команд -> `Command_template.xml` |

`document.generatedTypes` — ровно 5 записей в фиксированном порядке:

| name | category |
|---|---|
| `DocumentObject.<Имя>` | `Object` |
| `DocumentRef.<Имя>` | `Ref` |
| `DocumentSelection.<Имя>` | `Selection` |
| `DocumentList.<Имя>` | `List` |
| `DocumentManager.<Имя>` | `Manager` |

## Подстановки: реквизиты и ТЧ

| Placeholder | Что подставляется |
|---|---|
| `attribute.uuid` / `.name` / `.synonym` | идентификация реквизита |
| `attribute.type` | XML-фрагмент содержимого `<Type>` |
| `attribute.choiceParameterLinks` | список `{name, dataPath, valueChange}` |
| `tabularSection.uuid` / `.name` / `.synonym` | идентификация ТЧ |
| `tabularSection.generatedTypes` | 2 записи: `TabularSection` и `TabularSectionRow` |
| `tabularSection.standardAttributes` | список (обычно только `LineNumber`) |
| `tabularSection.attributes` | список реквизитов ТЧ |
| `tabularSectionAttribute.*` | то же, что `attribute.*`, для реквизита ТЧ |
| `standardAttribute.name` / `.fillChecking` / `.synonym` | стандартный реквизит |
| `characteristic.types.*` / `characteristic.values.*` | пути характеристики |

## Подстановки: формы, макеты, команды

| Placeholder | Что подставляется |
|---|---|
| `form.uuid` / `.name` / `.synonym` | идентификация формы |
| `form.usePurposes` | список назначений (`PlatformApplication`, ...) |
| `template.uuid` / `.name` / `.synonym` / `.templateType` | идентификация макета |
| `command.uuid` / `.name` / `.synonym` | идентификация команды |
| `command.group` | `CommandGroup.<Имя>` или пусто |
| `command.commandParameterType` | XML-фрагмент типа параметра или пусто |

## Assets: тела форм и макетов

| Файл | Что это | Подстановка |
|---|---|---|
| `Assets/Form_Object.xml` | основная форма документа (реквизит `Объект`, поля Number/Date) | `{{document.name}}` в `cfg:DocumentObject.<Имя>` |
| `Assets/Form_Choice.xml` | форма выбора (динамический список) | `{{document.name}}` в `MainTable Document.<Имя>` |
| `Assets/Form_List.xml` | форма списка (динамический список) | `{{document.name}}` в `MainTable Document.<Имя>` |
| `Assets/Template_Spreadsheet.xml` | тело макета SpreadsheetDocument | нет |
| `Assets/CommandModule.bsl` | модуль команды | нет |
| `Assets/FormModule.bsl` | пустой модуль формы | нет |

Правила:

1. Asset копируется целиком, без разметки структуры — это не шаблон,
   а готовый файл платформы.
2. Заменяется только имя объекта в трёх формах. Всё остальное
   (`Объект.Number`, `Объект.Date`, id элементов, настройки списка)
   переносится как есть.
3. Для формы без привязки к объекту (служебной) берётся `Form_Object.xml`
   с удалённым блоком `Attributes` — либо готовится отдельный asset,
   если такая форма нужна регулярно.

## Значения по умолчанию

Если параметр не задан, рендер обязан подставить одно из значений ниже,
иначе в XML попадёт пустая строка вместо enum-значения.

| Placeholder | По умолчанию |
|---|---|
| `standardAttribute.fillChecking` | `DontCheck` |
| `template.templateType` | `SpreadsheetDocument` |
| `form.usePurposes` | `PlatformApplication`, `MobilePlatformApplication` |
| `document.numerator` | пусто |
| `document.standardAttributes` | пусто (блок не пишется) |
| `document.characteristics` | пусто (контейнер остаётся `<Characteristics/>`) |
| `document.basedOn`, `document.registerRecords` | пусто |
| `document.inputByString` | `Document.<Имя>.StandardAttribute.Number` |
| `document.dataLockFields` | пусто |
| `document.default*Form`, `document.auxiliary*Form` | пусто |
| `command.group`, `command.commandParameterType` | пусто |
| `attribute.choiceParameterLinks`, `tabularSectionAttribute.choiceParameterLinks` | пусто |
| `*.synonym` | один элемент `{lang: "ru", content: <Имя>}` |

## Куда пишется результат

| Что | Куда |
|---|---|
| документ | `Documents\<Имя>.xml` |
| реквизиты, ТЧ, команды | inline в `Documents\<Имя>.xml` |
| форма (объявление) | `Documents\<Имя>\Forms\<ИмяФормы>.xml` |
| форма (тело) | `Documents\<Имя>\Forms\<ИмяФормы>\Ext\Form.xml` |
| форма (модуль) | `Documents\<Имя>\Forms\<ИмяФормы>\Ext\Form\Module.bsl` |
| макет (объявление) | `Documents\<Имя>\Templates\<ИмяМакета>.xml` |
| макет (тело) | `Documents\<Имя>\Templates\<ИмяМакета>\Ext\Template.xml` |
| команда (модуль) | `Documents\<Имя>\Commands\<ИмяКоманды>\Ext\CommandModule.bsl` |
| модули объекта/менеджера | `Documents\<Имя>\Ext\ObjectModule.bsl`, `ManagerModule.bsl` |
| справка | `Documents\<Имя>\Ext\Help.xml`, `Ext\Help\<язык>.html` |
| корень дампа | `Configuration.xml` (из шаблона) |
| язык | `Languages\<Имя>.xml` |

`ConfigDumpInfo.xml` **не создаётся** при сборке: платформа пишет его сама
при `DumpConfigToFiles`, для `LoadConfigFromFiles` он не нужен.

## Минимальный набор для валидного объекта

Пустой дамп — это `Configuration.xml` + `Languages\<Имя>.xml`.
Документ без детей добавляет один файл `Documents\<Имя>.xml` и строку
декларации в `Configuration.xml`. Каждый ребёнок добавляет свои файлы:

| Ребёнок | Файлы |
|---|---|
| реквизит | только inline в `Documents\<Имя>.xml` |
| табличная часть | только inline в `Documents\<Имя>.xml` (реквизиты ТЧ — тоже inline) |
| форма | объявление + тело + (опционально) модуль |
| макет | объявление + (опционально) тело |
| команда | inline в `Documents\<Имя>.xml` + (опционально) модуль |

Порядок сборки:

1. `Configuration_template.xml` -> `Configuration.xml`
   (декларации в порядке из XDTO);
2. `Languages\Language_template.xml` -> `Languages\<Имя>.xml`;
3. `Document_template.xml` -> `Documents\<Имя>.xml`;
4. `Form_template.xml` -> `Documents\<Имя>\Forms\<ИмяФормы>.xml`;
5. `Assets\Form_Object.xml` (или `Form_Choice.xml` / `Form_List.xml`) ->
   `...\Forms\<ИмяФормы>\Ext\Form.xml`;
6. `Template_template.xml` -> `Documents\<Имя>\Templates\<ИмяМакета>.xml`;
7. `Assets\Template_Spreadsheet.xml` -> `...\Templates\<ИмяМакета>\Ext\Template.xml`;
8. модули (`Assets\FormModule.bsl`, `Assets\CommandModule.bsl`) — по необходимости.

Шаги 1–4, 6 — рендер шаблонов. Шаги 5, 7, 8 — копирование asset'ов
с заменой `{{document.name}}` в теле формы.

Проверка: `LoadConfigFromFiles` -> `UpdateDBCfg` -> `DumpConfigToFiles`.
Свежий дамп должен совпасть с рендером (кроме BOM и `ConfigDumpInfo.xml`,
который появляется только в дампе).

## Что осталось вне шаблонов

| Что | Где живёт | Почему |
|---|---|---|
| модуль объекта | `Documents\<Имя>\Ext\ObjectModule.bsl` | текст на BSL, копируется/пишется вручную |
| модуль менеджера | `Documents\<Имя>\Ext\ManagerModule.bsl` | то же |
| справка | `Documents\<Имя>\Ext\Help.xml`, `Ext\Help\ru.html` | контент |
| картинки, ExternalProperty | `Ext\*` | бинарные данные |

Модули и `Help` **не** описываются в XML объекта — платформа их не пишет
в `Properties`, поэтому и placeholders для них нет. Модули команды и
формы лежат готовыми копиями в `Assets\`.

## Слои: структура и значения

Шаблоны задают структуру и значения по умолчанию. Изменение конкретных
свойств (числа, перечисления, `MinValue`/`MaxValue`/`FillValue`, флаги)
остаётся за существующим слоем значений — `set_property_value` /
`apply_value_edit` из `Core/scripts/gen_*_matrix.py`. Поэтому матрица
вариантов не ломается: рендер даёт базу, правки применяются после.

## Идентификаторы

`uuid`, `TypeId`, `ValueId` **никогда** не берутся из донора. Они
генерируются детерминированно от `kind + name + role`, чтобы повторный
рендер того же объекта давал тот же XML. Имена `GeneratedType`
собираются из фактического имени объекта, а не копируются.

## Версия формата

`version="2.20"` зафиксирована под платформу 8.3.27. При смене версии
платформы шаблон пересобирается из свежего дампа, а не правится вручную.
