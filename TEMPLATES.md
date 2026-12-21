# Шаблоны: правила «пустышек»

**Статус:** проект. Определяет, что лежит в `data/templates/` и чем шаблон
отличается от готового XML.

---

## 1. Определение

**Шаблон («пустышка»)** — скелет XML-объекта, в котором:

- есть **только структура**: оболочка `MetaDataObject`, вид, `InternalInfo`,
  `Properties`, `ChildObjects`, порядок элементов;
- **нет ни одного платформенного значения по умолчанию** (`true`, `9`,
  `Nonperiodical`, `Allow`, `DontUse`, `Managed`, …);
- всё, что является значением, — **подстановка** `{{контекст.свойство}}`;
- всё, что является списком, — цикл `{{#each}}` + фрагмент;
- всё, что является блочным свойством, — `{{#if}}` + фрагмент.

### Пример: было (полноценный XML)

```xml
<Properties>
  <Name>{{document.name}}</Name>
  <Synonym>…</Synonym>
  <Comment/>
  <UseStandardCommands>true</UseStandardCommands>
  <NumberType>String</NumberType>
  <NumberLength>9</NumberLength>
  <NumberAllowedLength>Variable</NumberAllowedLength>
  <NumberPeriodicity>Nonperiodical</NumberPeriodicity>
  <CheckUnique>true</CheckUnique>
</Properties>
```

### Пример: стало (пустышка)

```xml
<Properties>
  <Name>{{document.name}}</Name>
  <Synonym>{{#each document.synonym}}…{{/each}}</Synonym>
  <Comment>{{document.comment}}</Comment>
  <UseStandardCommands>{{document.useStandardCommands}}</UseStandardCommands>
  <NumberType>{{document.numberType}}</NumberType>
  <NumberLength>{{document.numberLength}}</NumberLength>
  <NumberAllowedLength>{{document.numberAllowedLength}}</NumberAllowedLength>
  <NumberPeriodicity>{{document.numberPeriodicity}}</NumberPeriodicity>
  <CheckUnique>{{document.checkUnique}}</CheckUnique>
</Properties>
```

Значения приходят из спецификации кейса. Если значение не задано — элемент
**не пишется** (§3), и решение принимает платформа при загрузке. Мы не храним
платформенные умолчания и не переписываем их.

---

## 2. Правила

| # | Правило | Проверка |
|---|---|---|
| 1 | Ни одного литерального значения в `<Properties>` | в шаблоне нет текста между тегами свойства, кроме `{{…}}` |
| 2 | **Состав** свойств и типов — из XDTO; **порядок** — из поведения платформы (§6) | порядок сверяется с эталонной выгрузкой платформы, а не с последовательностью XDTO |
| 3 | Имена контекста — из дескриптора вида | `{{<context>.<prop>}}` |
| 4 | Фрагменты — без оболочки, без `<?xml?>`, без отступа | как в прежнем `template/README.md` |
| 5 | Идентификаторы — только подстановки (`uuid`, `TypeId`, `ValueId`) | нет литеральных GUID |
| 6 | Блочные свойства — `{{#if}}`; списки — `{{#each}}` | нет «одного примера» вместо цикла |
| 7 | Шаблон не содержит тел (форм, макетов, модулей) | тела — в `bodies/` |
| 8 | `version` — параметр рендера, не константа | нет фиксированной версии формата |

Правило 1 — главное. Любое литеральное значение означает, что мы зафиксировали
частное решение платформы и обязаны его сопровождать.

Правило 2 — исправлено относительно первой редакции документа: **порядок из
XDTO не является аксиомой**. XDTO даёт состав и типы, порядок проверяется на
платформе (§6).

---

## 3. Пустое значение

| Случай | Результат |
|---|---|
| скалярное пусто | элемент **не пишется** |
| пустой список | контейнер **не пишется** |
| пустой `{{#if}}` | блок **не пишется** вместе с контейнером |
| значение задано | элемент пишется в порядке платформы |

Отличие от прежнего поведения («пустое → самозакрывающийся») принципиально:
`<Prop/>` — это **явное** значение «пусто», а не отсутствие значения.
Платформа различает эти случаи.

---

## 4. Что скопировано: аудит реальным чтением

В `data/templates/` скопирован каталог `template/` **как есть** (218 файлов,
1 411 642 Б, побайтово). Это материал, а не целевое состояние.

### 4.1 Измерения

| Показатель | Значение |
|---|---|
| Шаблонов `*_template.xml` | 127 файлов, 242 933 символа |
| Подстановок в шаблонах | 44 747 символов — **18,4 %** |
| Литеральных листьев в шаблонах | **968** (было 1 277) |
| Шаблонов с 0 литералов | 19 |
| Шаблонов с ≤ 3 литералов | 47 |
| Тела (`Assets/`) до удаления | 907 337 символов = **78,9 %** всего XML |
| из них один СКД | 890 529 символов = **77,4 %** |

### 4.2 Что прочитано и чем является

| Файл | Литералов | Что внутри | Вердикт |
|---|---:|---|---|
| `Bots/Bot_template.xml` | 1 | `<Predefined>true</Predefined>` | почти пустышка: одно умолчание |
| `Documents/Template_template.xml` | 0 | только подстановки | **эталонная пустышка** |
| `Roles/Role_template.xml`, `Styles/Style_template.xml`, `SessionParameters/…`, `SettingsStorages/…`, `Predefined_template.xml`, `WebService*` | 0 | только подстановки | пустышки |
| `Documents/DocumentAttribute_template.xml` (и аналоги реквизитов) | 13–17 | `PasswordMode=false`, `MarkNegatives=false`, `MultiLine=false`, `MinValue/MaxValue xsi:nil`, `FillFromFillingValue=false`, `FillChecking=DontCheck`, `ChoiceFoldersAndItems=Items`, `QuickChoice=Auto`, `CreateOnInput=Auto`, `Indexing=DontIndex`, `FullTextSearch=Use`, `DataHistory=Use` | умолчания платформы, не данные донора |
| `Catalogs/Catalog_template.xml` | 30 | `HierarchyFoldersAndItems`, `9`, `25`, `String`, `Variable`, `WholeCatalog`, `AsDescription`, `Auto`, `InDialog`, `BothWays`, `Begin`, `Directly`, `Managed`, `Use` | умолчания платформы |
| `Documents/Document_template.xml` | 25 | тот же характер (`Nonperiodical`, `9`, `Allow`, `AutoDeleteOnUnpost`, …) | умолчания платформы |
| `ChartsOfAccounts/ChartOfAccounts_template.xml` | 74 | признаки учёта + блок стандартных реквизитов | тяжёлый, но не донор |
| **`Configuration_template.xml`** | **104** | `Name=Конфигурация`, **7 пар `ContainedObject` с литеральными GUID** (`ObjectId` — реальные идентификаторы объекта), 30+ записей `app:functionality` с `true/false`, режимы (`ManagedApplication`, `Russian`, `Taxi`, `Normal`) | **полноценный дамп**, не пустышка |
| **`ChartOfCalculationTypesStandardTabularSections_template.xml`** | ~~114~~ **0** | было: три стандартные ТЧ с русскими синонимами и полными блоками умолчаний. **Переведено в данные**: `defaults/standard/ChartOfCalculationTypes.json` + общие фрагменты `Shared/StandardTabularSection_template.xml`, `Shared/StandardAttribute_template.xml`. Паритет с прежним блоком проверяется тестом |
| `Documents/Assets/Template_DataCompositionSchemaExt.xml` | **7 601**, 211 GUID | настоящая СКД: `НачисленияУдержанияОбъединенные`, `ВидЗанятости`, `МесяцНачисления`… | **донорское тело**, удалено |
| `Documents/Assets/Template_DataCompositionSchema.xml` | 4 | объявление макета `ОсновнаяСхемаКомпоновкиДанных` | образец объекта, кодом не используется, удалён |
| `Documents/Assets/Form_*.xml`, `Form_Ordinary.bin`, `Template_Spreadsheet.xml` | 12–49 | настоящие тела форм и табличного макета | тела, не шаблоны (переедут в `bodies/`) |

### 4.3 Решение по СКД

Удалены два файла:

```
Documents/Assets/Template_DataCompositionSchemaExt.xml   890 529 символов
Documents/Assets/Template_DataCompositionSchema.xml        1 286 символов
```

Обоснование: это **не шаблон, а тело**, и единственный файл, который по объёму
перекрывает весь остальной корпус (77,4 % XML). После удаления доля «настоящего
XML» в дереве падает с 78,9 % до ~6 %.

Проверка зависимостей (по исходному проекту, только чтение):

| Место | Что делает | Следствие |
|---|---|---|
| `Core/template_object.py:541-543` | для любого `Template.templateType != SpreadsheetDocument` берёт этот asset | построение СКД-макета без файла невозможно — это ожидаемо, тело даст слой `bodies/` |
| `template/matrix_rules.json:710-715` | `MainDataCompositionSchema` → `templateType: DataCompositionSchema` | кейс СКД-макета получает статус `deferred` до появления продюсера тела |
| остальной код | ссылок нет | — |

Удаление обратимо: файлы остались в `metadata_tools\template\`.

### 4.4 Вывод аудита

Гипотеза «сильно отклоняется только макет СКД» верна **как оценка объёма**, но
не как оценка числа нарушений:

- по объёму — да, СКД был 77 % XML и удалён;
- по числу нарушений — нет: **968 литеральных листьев** в 109 шаблонах, из них
  два — настоящий донорский XML (`Configuration_template.xml`,
  `ChartOfCalculationTypesStandardTabularSections_template.xml`);
- остальное — платформенные умолчания, которые в пустышке должны стать
  подстановками.

---

## 5. Чего не хватает (перечень видов)

Покрытие коллекций полное (47), но авторитетный перечень видов — не константа,
а `ConfigurationChildObjects` XDTO-модели установленной платформы.

| Источник | Что даёт |
|---|---|
| XDTO `ConfigurationChildObjects` | полный список коллекций и видов |
| `ExternalDataSource` (вложенные) | `Table`, `TableField`, `Cube`, `DimensionTable`, `DimensionTableField`, `Function` — есть |
| `WebService` / `HTTPService` / `IntegrationService` | `Operation`, `OperationParameter`, `URLTemplate`, `URLTemplateMethod`, `IntegrationServiceChannel` — есть |
| Служебные | `Configuration`, `Language`, `Predefined`, `Form`, `Template`, `Command` — есть |
| Кандидаты | виды модели, отсутствующие в старом списке `SUPPORTED` (например, `Interface` в части версий) |

Правило: перечень видов **вычисляется** из модели, а не поддерживается руками.

---

## 6. Порядок элементов: измеренный факт

Порядок — **не** следствие XDTO-последовательности и **не** следствие XSD.
Истина — только выгрузка платформы после загрузки объекта.

### 6.1 Измерено на 8.3.27.2214

Проба «голого» объекта для `Subsystem`, `WebSocketClient`, `ChartOfAccounts`
показала: **XSD расходится с выгрузкой**. Шаблоны, приведённые к порядку XSD,
стали неверными; после возврата к порядку выгрузки — верны.

| Вид | Порядок выгрузки | Порядок XSD 2.20 |
|---|---|---|
| Subsystem | `IncludeHelpInContents, IncludeInCommandInterface, UseOneCommand, …` | `IncludeHelpInContents, UseOneCommand, IncludeInCommandInterface, …` |
| WebSocketClient | `Predefined, AutoConnect, ServerURL, …` | `Predefined, ServerURL, … AutoConnect` |
| ChartOfAccounts | `DataHistory, UpdateDataHistoryImmediatelyAfterWrite, ExecuteAfterWrite…, ObjectPresentation, …` | `DataHistory, ObjectPresentation, …, UpdateDataHistory…` |

Отдельно: XSD объявляет `InternalInfo` необязательным (`minOccurs="0"`), а
платформа **требует** его для видов с генерируемыми типами — без него
`Catalog` отвергается с «Отсутствует внутренняя информация».

Вывод: XSD — гипотеза о структуре, а не контракт.

### 6.2 Правило

| Источник | Роль |
|---|---|
| **выгрузка платформы** (`defaults/kinds/<Kind>.json`, `authoritative: true`) | **истина**: порядок свойств и значения |
| XSD (`data/schema/<версия>.json`) | подсказка: обязательность элементов, порядок детей, кросс-проверка |
| XDTO (`.res`) | состав видов, типы, перечисления — не порядок |

Правило действует и для `pair`-режима: порядок, отличный от выгрузки, даст
ложную дельту при сравнении.

### 6.3 Как проверяется

`xgen schema check` различает два уровня:

| Уровень | Источник сравнения | Влияет на код выхода |
|---|---|---|
| `error` | выгрузка платформы (проба есть) | да |
| `hint` | XSD (пробы нет) | нет |

Файл `defaults/kinds/<Kind>.json` считается истиной только с
`authoritative: true`; JSON, собранный из шаблона, игнорируется как источник
порядка. Так исключён самообман «шаблон совпал сам с собой».

### 6.4 Что это дало

- 3 шаблона были бы испорчены «правкой по XSD» — вовремя возвращены;
- найден обязательный `InternalInfo`, которого XSD не требует;
- проверка порядка стала автоматической и не зависит от веры в схему.

---

## 7. Две формы одного объекта

«Пустышка без умолчаний» и «минимум различий от платформы» — разные цели, и
обе нужны. Поэтому у объекта две формы:

| Форма | Кто создаёт | Назначение |
|---|---|---|
| **shell** | мы, из шаблона + спецификации | вход генерации; не хранит решений платформы |
| **platform-normalized** | платформа (выгрузка после загрузки shell) | эталон для сравнения, минимум различий |

Правило: **platform-normalized форма не пишется руками и не хранится как
шаблон** — она получается прогоном и кэшируется как эталон кейса с диджестом.
Профиль `full` в генераторе выдаёт именно её; профиль `shell` — исходную
пустышку.

Это снимает противоречие: шаблон остаётся пустым, а потребитель, которому нужен
минимальный diff, получает платформенную форму, а не наш пересказ умолчаний.

---

## 8. Критерии готовности каталога шаблонов

1. Для каждого вида из XDTO-модели есть `*_template.xml`-пустышка и дескриптор.
2. В пустышках нет литеральных значений (правило 1) — проверяется тестом.
3. Порядок берётся из выгрузки платформы (`defaults/kinds/<Kind>.json`,
   `authoritative: true`) и проверяется `xgen schema check`; XSD — подсказка (§6).
4. Каждая пустышка загружается платформой и выгружается обратно; выгрузка
   сохраняется как эталон (единственный «настоящий XML» в проекте).
5. Тел в `data/templates/` нет; тела — в `bodies/` (§4.3).
