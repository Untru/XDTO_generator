# План адаптации под любую версию выгрузки платформы

Основание: XDTO-модели лежат **в ресурсах платформы** (`bin/*_root.res`,
ресурс `model.xdto`). Проект уже читает их напрямую
(`XDToModel.from_platform_bin`), поэтому свойства, типы и перечисления
подхватываются для установленной версии без выгрузки XSD.

Сопоставление версий:

| Платформа | Формат выгрузки | Видов в XDTO |
|---|---|---:|
| 8.3.26.1498 | 2.19 | 77 |
| 8.3.27.2214 | 2.20 | 78 |
| 8.5.1.1150 | 2.21 | 79 |
| 8.5.4.1306 | 2.22 | 80 |

## 1. Что реально меняется между версиями

Данные сняты скриптом `scratch/xdto_diff.py` (полный отчёт —
`scratch/xdto_diff.json`).

### 2.19 → 2.20

- видов: 77 → 78, добавлен `WebSocketClient`;
- добавлено `TabularSection.LineNumberLength` (в 2.19 его нет);
- изменено перечисление `FormatVersion`;
- порядок `ChildObjects` отличается;
- «висячих» типов нет (0).

### 2.20 → 2.21

- видов: 78 → 79, добавлен `PaletteColor`;
- изменены 7 видов, в том числе:
  - `Configuration` +15 свойств (`Auxiliary*Form`, `Caption`,
    `ShortCaption`, `ClientApplicationTheme`,
    `ClientApplicationWindowsOpenVariant`,
    `MainClientApplicationWindowInterfaceVariant`,
    `Version85InterfaceMigrationMode` и т.д.);
  - `CommonForm` / `Form` — `UseInInterfaceCompatibilityMode`;
  - `EnumValue` — `Color`;
  - `Report` / `ExternalReport` — `AuxiliaryVariantForm`;
  - `MetaDataObject` — `PaletteColor`;
- добавлено 41 перечисление, изменено 18 (включая
  `InterfaceCompatibilityMode`, `ClientApplicationInterfaceVariant`);
- порядок `ChildObjects` отличается;
- «висячих» типов нет (0).

### 2.21 → 2.22

- видов: 79 → 80, добавлен `Queue` (коллекция `Queues`; дети `Dimension`,
  `Attribute`; свойства `Transactioned`, `ProcessingPortionSize`,
  `AutoProcessing`, тело `Ext/ManagerModule.bsl`);
- `Configuration`: `DynamicDataRestructuringUseMode` (умолчание `Use`) —
  единственное новое свойство 2.22, которое платформа пишет в обычной
  выгрузке; также добавлены `ActionOnConfigurationObjectMissing`,
  `ActionOnExtendedConfigurationObjectsMissing`,
  `DefaultExtensionPropertyCheckAction`,
  `TypeReductionByConfigurationExtensionMode` (только расширения);
- `Report`: `MainAnalyticsSystemSchema` (пусто в обычной выгрузке) +
  `ActionOnConfigurationObjectMissing`;
- `ActionOnConfigurationObjectMissing` добавлено в модель всех видов
  метаданных, `ActionOnConfigurationExtensionChangeError` — у
  `CommonForm`, `CommonTemplate`, `Form`, `Template`; в обычной
  конфигурации (`854CF`) они не выводятся, только в расширениях (`854CFE`);
- перечисления: добавлены `ActionOnExtensionCheckFailure`,
  `DynamicDataRestructuringUseMode`, `ExtensionUseObjectCategory`,
  `QuerySourceType`; `FormatVersion` +`2.22` и новые значения в 4
  перечислениях; `XCFFormat` удалён;
- порядок `ChildObjects`: `Queue` после `PaletteColor` (`child_order/2.22.json`,
  50 видов);
- «висячих» типов нет (0).

Особенности 8.5.4, измеренные на платформе:

- `Queue.Dimension`/`Attribute` со ссылочным типом (`CatalogRef`,
  `CatalogObject`, `CatalogSelection`, `CatalogList`,
  `ConstantManagerRef`, `DocumentRef`) валят `DESIGNER` 8.5.4 с
  `0xC0000005` при `LoadConfigFromFiles`; примитивные `xs:*` грузятся.
  В матрице для `Queue` оставлены только примитивные типы
  (`matrix_rules.json::primitiveTypeChildren`);
- пустой `Queue.ManagerModule` не нормализуется в отсутствие файла:
  `/CompareCfg` печатает «Модуль менеджера - Изменено». У обычного
  `CommonModule` пара `absent → empty` по-прежнему равенство
  (`data/pairs/bodies.json::not_equal_bodies` только для `Queue`);
- в установке 8.5.4 x86 нет `ibcmd.exe`, поэтому проверка выполнялась
  `1cv8.exe DESIGNER`: `CREATEINFOBASE`, `/LoadConfigFromFiles`,
  `/DumpCfg`, `/DumpConfigToFiles`, `/CompareCfg`.

Вывод: различия **данные**, а не архитектура. Основную работу делает
XDTO-модель; версионно-зависимыми остаются только:

1. порядок объявлений `ChildObjects` в выгрузке;
2. атрибут `version` в XML/телах;
3. умолчания и корневые перечисления (`CompatibilityMode` и т.п.);
4. шаблоны/дескрипторы для **новых видов** (`PaletteColor`, `Queue`).

## 2. Целевая архитектура

### 2.1. Профиль версии из ресурсов платформы

Модуль `xgen/model/versions.py` (реализован):

```text
VersionProfile:
  platform_version   # 8.3.27.2214
  xml_version        # 2.20 (из data/versions.json)
  model              # XDToModel.from_platform_bin(bin)
  kinds              # из model.kinds
  child_order        # канонический порядок выгрузки
  templates_version  # версия для атрибутов version=
```

`data/versions.json` — единственная таблица, которую добавляем руками
при выходе новой платформы:

```json
{"versions": [
  {"platform": "8.3.26", "xml": "2.19"},
  {"platform": "8.3.27", "xml": "2.20"},
  {"platform": "8.5.1", "xml": "2.21"},
  {"platform": "8.5.4", "xml": "2.22"}
]}
```

CLI `--version` выбирает профиль; `--xml-version` остаётся ручным
override. Модель всегда читается из `bin` выбранной платформы.

### 2.2. Порядок ChildObjects

XDTO-модель даёт **набор** детей (`ConfigurationChildObjects`), но не
порядок выгрузки: в 2.20 модель ставит `Bot`/`WebSocketClient` в конец,
а платформа выгружает их после `DefinedType`/`WSReference`.
Поэтому порядок — это **данные версии**:

```text
data/kinds/child_order/<xml>.json   # полный список видов
```

Скрипт `xgen versions --probe` (или отдельный
`scratch/child_order_probe.py`) собирает конфигурацию со всеми видами,
импортирует её платформой, экспортирует и берёт порядок из
`Configuration.xml`. Это один прогон на версию; результат — JSON.

`generate._child_order(xml_version, model)`:

1. берёт `model.child_object_order("Configuration")` как набор видов;
2. если есть `child_order/<xml>.json` — возвращает его (проверив, что
   набор совпадает; лишние/недостающие виды диагностируются);
3. иначе — порядок модели + предупреждение.

`data/schema/*.json` перестаёт быть обязательным для генерации: он
нужен только для валидации/тестов, а порядок свойств задают шаблоны.

### 2.3. Версия в шаблонах и телах

Реализовано в `xgen/textio.py` + `xgen/versioning.py`:

- шаблоны и XML-ассеты остаются под 2.20, но при записи
  `format_version` меняет `version="2.20"` на формат профиля;
- активный формат передаётся через `contextvars`, поэтому его видят
  и рендер, и `defaults`, и тела, записанные в глубине сборки;
- `write_binary` распознаёт XML в `.bin` (`Package.bin`, `Form.bin`)
  и пропускает его через ту же замену, двоичные ассеты не трогает;
- `xmlns:pal` добавляется только туда, куда его пишет платформа:
  в MDClasses-файлы (после `xmlns:lf`) и в табличный документ;
  в `extrnprops`-телах (Help/Predefined/Aggregates) его нет.

Это одна точка изменения. Для 2.19, 2.21 и 2.22 формат отличается
номером и `pal`; структуру задают шаблоны. Версионные ветки в шаблонах —
`v21` (≥ 2.21) и `v22` (≥ 2.22); `v21` остаётся истинным для 2.22.

### 2.4. Умолчания и корневые перечисления

`data/defaults` и `data/root_enums.json` сняты с 8.3.27. Для новой
версии:

- `defaults_probe` уже умеет снимать умолчания с платформы;
- хранить не полную копию, а **overlay**:
  `data/defaults/<xml>/overrides.json` только для изменённых видов;
- `root_enums.json` (CompatibilityMode, InterfaceCompatibilityMode)
  тоже overlay на версию;
- при отсутствии overlay используются базовые 2.20-данные.

Новые свойства 2.21 (`Configuration.Auxiliary*Form` и т.д.) не требуют
кода: они появятся в `model.properties`, а шаблон/умолчания добавятся
в overlay. Если шаблон ещё не знает свойство, кейс уходит в `excluded`
с причиной, а не падает.

Реализовано:

- `data/defaults/2.21/overrides.json` и `2.22/overrides.json` — отличия
  версии от базы 2.20 (2.22 = 2.21 + `DynamicDataRestructuringUseMode`,
  `MainAnalyticsSystemSchema`, умолчания `Queue`);
- `data/root_enums/2.19.json`, `2.21.json`, `2.22.json` — список
  `CompatibilityMode` на формат (`Version8_3_26` / `Version8_5_1` /
  `Version8_5_4`);
- `defaults.property_available` отсекает свойства из overlay **любых**
  более поздних версий (2.21/2.22) при работе под 2.20, даже если модель
  прочитана с новой платформы;
- `xgen versions --check` показывает виды без шаблонов, а `gen pair`,
  `gen matrix` и алиас `combine` пропускают такой вид с записью в
  `excluded`.

### 2.5. Новые виды

`PaletteColor` (2.21) — новый корневой вид. Минимальная адаптация:

1. добавлены `data/templates/PaletteColors/PaletteColor_template.xml`
   и `PaletteColor.json`; `Color` платформа пишет без `xsi:type`;
2. порядок — после `Bot` (`data/kinds/child_order/2.21.json`, 49 видов);
3. если шаблона нет — `--kind all` и матрица **пропускают вид** с
   записью в `excluded` («нет шаблона вида»), а не падают;
4. `xgen versions --check` показывает список видов без шаблонов.

`Queue` (2.22) — новый корневой вид (50-й, после `PaletteColor`):

1. `data/templates/Queues/Queue.json` + `Queue_template.xml`,
   `QueueDimension_template.xml`, `QueueAttribute_template.xml`;
   роли `QueueMessage`/`Record` и `QueueManager`/`Manager`
   (`xr:GeneratedType`); дети — `Dimension`, `Attribute`; модуль
   менеджера `Ext/ManagerModule.bsl` пишется общим продюсером `*Module`;
2. умолчания 2.22: `Transactioned=true`, `ProcessingPortionSize=1000`,
   `AutoProcessing=true` — в `data/defaults/2.22/overrides.json`;
3. 8.5.4 `DESIGNER` падает на ссылочном типе `Queue.Dimension`/`Attribute`
   (`CatalogRef`/`CatalogObject`/`CatalogSelection`/`CatalogList`/
   `ConstantManagerRef`/`DocumentRef`); в матрице оставлены только `xs:*`
   (`matrix_rules.json::primitiveTypeChildren`);
4. пустой `Queue.ManagerModule` 8.5.4 не нормализует в отсутствие файла:
   пара `absent → empty` помечена `changed` (`not_equal_bodies`), у
   `CommonModule` она остаётся `equal`;
5. `2.22` — последняя версия в `data/versions.json`; `8.5.4` x86-установка
   не содержит `ibcmd.exe` — для проверки используется `1cv8.exe DESIGNER`.

Для 2.19 `WebSocketClient` просто отсутствует в модели — достаточно
`_child_order` из профиля, никаких правок кода.

## 3. Скрипты и CLI

| Инструмент | Назначение |
|---|---|
| `scratch/xdto_diff.py` | diff XDTO-моделей установленных платформ (уже есть) |
| `scratch/child_order_probe.py` | сборка всех видов + один экспорт → `child_order/<xml>.json` |
| `scratch/version_probe.py` | импорт/экспорт произвольного дерева и сверка |
| `xgen versions` | список версий, видов, шаблонов, покрытия |
| `xgen versions --check --version X` | чего не хватает для версии |
| `xgen defaults probe --version X` | снять умолчания вида/корня |
| `gen matrix --kind all --version X` | одна конфигурация со всеми видами |
| `gen pair --kind all --version X` | две конфигурации, дельта по свойствам |

## 4. Порядок адаптации к новой версии

1. Добавить строку в `data/versions.json` (1 строка).
2. `xgen versions --check --version X` — список новых видов/свойств/
   перечислений и отсутствующих шаблонов.
3. `child_order_probe --version X` — один прогон, получить порядок.
4. `xgen defaults probe --version X` — снять умолчания и внести в
   overlay только отличия. Если у установки нет `ibcmd.exe` (8.5.4 x86),
   используется `1cv8.exe DESIGNER` (`CREATEINFOBASE`,
   `/LoadConfigFromFiles`, `/DumpCfg`, `/DumpConfigToFiles`, `/CompareCfg`);
5. Добавить шаблоны/дескрипторы для новых видов (если есть).
6. `gen matrix --kind all --version X --verify` — одна конфигурация,
   импорт/экспорт и сверка; `gen pair --kind all --version X --verify` —
   две конфигурации и один `/CompareCfg`.
7. Обновить `docs/platform_audit.md` и эталон digest.

## 5. Оценка усилий

| Сценарий | Код | Данные | Время |
|---|---|---|---|
| новая платформа в том же формате (2.20) | 0 | `versions.json`, возможно overlay умолчаний | 0,5 дня |
| новая версия формата (2.21) | параметр `xmlVersion` + порядок из модели | `child_order`, overlay умолчаний/перечислений | 1–2 дня |
| новый вид (`PaletteColor`) | 0 | шаблон + дескриптор + `child_order` | 0,5–1 день |
| новый вид со сложной структурой (Form/EDS) | возможно расширение `children.py` | шаблоны/ассеты | 2–5 дней |

Главный принцип: **код не знает версий**. Версия — это профиль
(`platform` → `xml`), модель из `*_root.res`, а всё версионное —
данные в `data/versions` и overlays.

## 6. Кросс-версионная проба

Скрипт `scratch/version_probe.py`: берёт конфигурацию со всеми видами,
убирает виды, которых нет в XDTO выбранной платформы, подменяет
`version="2.20"` и `CompatibilityMode`, импортирует, экспортирует и
сравнивает. Конфигурация — `scratch/all_kinds_base.py` (49 видов,
32 служебных объекта).

Итоговые результаты (`docs/version_probe_summary.json`):

| Платформа | Формат | Видов | Статус | Что понадобилось |
|---|---|---:|---|---|
| 8.3.27.2214 | 2.20 | 48 | proven, 0 diff | — |
| 8.3.26.1498 | 2.19 | 47 | proven, 0 diff | убрать `WebSocketClient`; `version=2.19`; `CompatibilityMode=Version8_3_26` |
| 8.5.1.1150 | 2.21 | 49 | proven, 0 diff | `version=2.21`; `pal`; overlay умолчаний; `PaletteColor` |
| 8.5.4.1306 | 2.22 | 50 | proven (Queue/CommonModule, 0 diff) | `version=2.22`; `pal`; overlay 2.22; `Queue`; проверка через `DESIGNER` (нет `ibcmd.exe`) |

Для 2.21 с телами (`gen matrix --kind Catalog --bodies`, 168 файлов
`Ext/*`) проба тоже `proven`, 0 diff. Это проверяет `write_binary`,
`version=2.21` в телах и `pal` в табличном документе.

Для 2.22 (8.5.4.1306) проверено:

- `gen matrix --kind Queue --no-forms` — 49 объектов (17 Queue-кейсов +
  helper'ы): `LoadConfigFromFiles` → `DumpConfigToFiles`, 0 отличий по
  48 XML/телам (`_manifest.json` — наш служебный файл);
- `gen pair --kind Queue --bodies` — 17 объектов на сторону, `platform_proven`
  (`/CompareCfg`: 27 объектов, 9 подтверждённых дельт, нормализация left/right
  чистая);
- `gen pair --kind CommonModule --bodies` — 13 объектов на сторону,
  `platform_proven`, `platform_equal: 1` (подтверждён `absent → empty`
  для обычного модуля).

Порядок из платформенного экспорта совпал с
`data/kinds/child_order/<xml>.json` для 2.19–2.21 (47/48/49 видов);
для 2.22 порядок — 2.21 + `Queue` после `PaletteColor` (50 видов).

## 7. Что уже проверено

- `XDToModel.from_platform_bin` читает 8.3.26.1498, 8.3.27.2214,
  8.5.1.1150, 8.5.4.1306; «висячих» типов 0.
- Прототип профиля: `data/versions.json` + `xgen/model/versions.py`
  (`xml_version("8.5.1.1150") == "2.21"`,
  `xml_version("8.5.4.1306") == "2.22"`).
- Кросс-версионная проба: 2.19, 2.20 и 2.21 — `proven` без diff;
  2.21 дополнительно проверена с телами `Ext/*` (см. раздел 6);
  2.22 — `Queue` и `CommonModule` пары `platform_proven` через DESIGNER.
- Порядок выгрузки снят с платформенных экспортов и лежит в
  `data/kinds/child_order/2.19.json`, `2.20.json`, `2.21.json`,
  `2.22.json`; `generate._child_order(xml_version, model)` читает их и не
  требует XSD для порядка.
- `xgen versions` показывает установленные платформы, формат и виды
  без шаблонов; `--check` возвращает 1, если чего-то не хватает.
- `scratch/child_order_probe.py` снимает порядок одной пробой на
  версию, `scratch/version_probe.py` проверяет произвольное дерево.
- Сводка пробы: `docs/version_probe_summary.json`.

### Отдельная находка: поиск исполняемых файлов

`platform.find("8.3.26.1498")` может вернуть
`C:\Program Files (x86)\1cv8\...\bin`, где лежит XDTO, но нет
`ibcmd.exe`. Для CLI нужно:

- `find` — оставить для XDTO (любой bin с ресурсами);
- `ibcmd`/`designer` — искать в **любом** установленном корне версии
  (`Program Files` и `Program Files (x86)`) и брать первый bin с
  нужным exe, а не падать на первом найденном.
- `--kind all` на 2.20: 4490 объектов, `platform_proven`,
  normalization чистая (см. `out/pair/all/`).
- diff-скрипт показывает объём изменений 2.19/2.21 без запуска
  платформы.
