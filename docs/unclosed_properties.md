# Незакрытые свойства: разбор по справке и платформе

Состояние на 8.3.27.2214. Источники: `onec-help` (SyntaxHelperContext),
XSD `v8.1c.ru-8.3-MDClasses.xsd` 2.20, пробы DESIGNER
(`LoadConfigFromFiles` → `DumpConfigToFiles`).

## Закрыто в этом разборе

| Вид | Свойство | Доказательство |
|---|---|---|
| Configuration | `BinaryDataStorageMode` | тег сохраняется платформой |
| Configuration | `BinaryDataBlockStorageUseMode` | тег сохраняется платформой |

Оба добавлены в `data/templates/Configuration_template.xml` со значением
`Use`; узкий прогон `Catalog --limit 1` — DESIGNER `rc 0`, повторная
выгрузка содержит оба тега.

## Требует отдельного кейса, а не слота в общем шаблоне

| Вид | Свойство | Почему |
|---|---|---|
| Attribute, Resource | `BinaryDataStorageLocationUse` | Реальное свойство 8.3.26. Платформа сохраняет `DontUse` **только** у реквизита типа `v8:ValueStorage`; на строковом реквизите тег даёт ошибку XDTO «Проверка дополнительного свойства». Нужен кейс с типом `ValueStorage`. |
| Attribute, Resource | `BinaryDataStorageLocationUseField` | Реальное свойство 8.3.26, платформа сохраняет ссылку. По справке — ссылка на реквизит типа `Булево`. Нужен companion-реквизит, иначе значение невалидно. |

Проверено: `<BinaryDataStorageLocationUseField>...Attribute.ПолеХранения</...>`
с булевым реквизитом загружается и сохраняется.

## Не применимо к нашему виду (чужая модель XDTO)

| Вид | Свойство | Фактический владелец |
|---|---|---|
| Dimension | `DocumentMap` | измерение **последовательности** (`ОбъектМетаданных: Измерение`), не измерение регистра |
| Dimension | `RegisterRecordsMap` | то же |
| Dimension | `RegisterDimension` | то же |
| Dimension | `LeadingRegisterData` | то же |
| Resource | `NameInDataSource` | `Куб`, `Поле`, `Таблица`, `ТаблицаИзмерения`; у `Ресурс` такого свойства нет |

## Устаревшие имена и алиасы

| Вид | Свойство | Что на самом деле |
|---|---|---|
| CommonModule | `Client` | Устаревший alias. В справке — `ClientOrdinaryApplication` и `ClientManagedApplication`; платформа выбрасывает `Client` при выгрузке. |
| Configuration | `SynchronousExtensionAndAddInCallUseMode` | Устаревшее имя. Актуальный тег — `SynchronousPlatformExtensionAndAddInCallUseMode`, он уже в шаблоне и сохраняется. |
| Configuration | `DefaultConstantForm` | В XDTO единственное число; реальный тег — `DefaultConstantsForm` (множественное), уже в шаблоне. |
| Configuration | `ConfigurationExtensionPurpose` | Имеет смысл только для конфигурации-расширения; в базовой конфигурации платформа выбрасывает. |
| Configuration | `KeepMappingToExtendedConfigurationObjectsByIDs` | То же: режим расширения, в базовой конфигурации выбрасывается. |

## Итог

Из 16 «пробелов»:

- **2 закрыты** (режимы хранения конфигурации);
- **2 требуют отдельного кейса** (хранение двоичных данных у реквизита/ресурса);
- **5 не применимы** к нашим видам (4 у `Dimension`, 1 у `Resource`);
- **5 — устаревшие имена/алиасы** либо уже покрыты под другим тегом.
