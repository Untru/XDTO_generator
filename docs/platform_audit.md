# Аудит видов платформой

Проверено видов в базовом аудите 2.20 (8.3.27.2214): **48**.

## Версия 8.5.4 / формат 2.22

- Новый корневой вид `Queue` (коллекция `Queues`, свойства
  `Transactioned`, `ProcessingPortionSize`, `AutoProcessing`, дети
  `Dimension`/`Attribute`, тело `Ext/ManagerModule.bsl`).
- `Configuration` получила `DynamicDataRestructuringUseMode` (умолчание
  `Use`), `Report` — `MainAnalyticsSystemSchema`; оба выводятся в обычной
  выгрузке 2.22. Свойства `ActionOnConfigurationObjectMissing`,
  `ActionOnConfigurationExtensionChangeError`,
  `ActionOnExtendedConfigurationObjectsMissing`,
  `DefaultExtensionPropertyCheckAction`,
  `TypeReductionByConfigurationExtensionMode` относятся к расширениям и в
  обычной конфигурации не выводятся — они исключены в `matrix_rules.json`.
- **DESIGNER 8.5.4 падает** (`0xC0000005`) на `LoadConfigFromFiles`, если
  `Queue.Dimension`/`Attribute` имеет ссылочный тип (`CatalogRef`,
  `CatalogObject`, `CatalogSelection`, `CatalogList`,
  `ConstantManagerRef`, `DocumentRef`). Примитивные `xs:*` грузятся. Для
  `Queue` в матрице оставлены только примитивные типы
  (`primitiveTypeChildren`).
- Пустой `Queue.ManagerModule` 8.5.4 **не нормализует** в отсутствие файла:
  `/CompareCfg` печатает «Модуль менеджера - Изменено». У обычного
  `CommonModule` пара `absent → empty` остаётся равенством
  (`CommonModule` проверен отдельно, `platform_equal: 1`). Исключение —
  `not_equal_bodies` в `data/pairs/bodies.json`.
- В установке 8.5.4 x86 нет `ibcmd.exe`; загрузка/выгрузка/`/CompareCfg`
  проверялись `1cv8.exe DESIGNER` (`CREATEINFOBASE`, `/LoadConfigFromFiles`,
  `/DumpCfg`, `/DumpConfigToFiles`, `/CompareCfg`).
- Проверено на 8.5.4: `gen matrix --kind Queue --no-forms` (49 объектов) —
  загрузка/выгрузка без отличий; пары `Queue` (17×2, `platform_proven`) и
  `CommonModule` (13×2, `platform_proven`).

| Итог | Видов |
|---|---:|
| `platform_proven` (наш XML = выгрузка) | 47 |
| `platform_normalized` (платформа изменила файлы) | 0 |
| отказы и сбои | 1 |

## Расширение парной матрицы (2.20)

Для словаря подписей парная матрица больше не исключает ссылочные свойства:
`MDObjectRef`/`MDListType`/`FieldList` дают пары «пусто → ссылка».
Добавлены формы владельца (`Default*Form`, `Auxiliary*Form`), `selfPath`
(`Report.MainDataCompositionSchema`, `Task.MainAddressingAttribute`) и
отдельные пары корня `Configuration`. Неподдерживаемые платформой
свойства родителя (например, `Catalog.Attribute.ScheduleLink`) остаются в
`excluded` с точной причиной, а не ломают импорт.

Измеренные `/CompareCfg` подписи складываются в
`docs/pair_label_evidence.json` (362 свойства по проверенным наборам).
Подпись и группы значений хранятся раздельно:

```json
"BasedOn": {
  "label": "Вводится на основании",
  "groups": ["Документы", "Справочники"],
  "confirmed": true,
  "sources": ["pair-cat-final3"]
}
```

`label` — собственная подпись свойства; `groups` — заголовки коллекций
значений (`Документы`, `Справочники`, `РегистрыСведений`). Иначе группа
подменяла подпись: например, `BasedOn` получал `Документы` вместо
`Вводится на основании`, а `DefaultRecordForm` — `РегистрыСведений`
вместо `Форма редакт. записи`.

Пересборка `Temp/model` — внешний шаг: `build_model.py` читает
`labels.rs` и `docs/pair_label_evidence.json`; новый формат словаря
поддерживается, старый список остаётся совместимым.

Проверено по `cc-1c-skills` и `MdClass.xcore`:

- `CommonModule.Client` в XML-формате отсутствует; реальные поля —
  `ClientManagedApplication` / `ClientOrdinaryApplication`. Слот модели
  `Client` — артефакт, парой не измеряется.
- `UseInTotals` (`ИспользованиеВИтогах`) — свойство `AccumulationRegisterDimension`;
  справка: «Для регистра накопления остатков (ВидРегистра = Остатки) это
  свойство не используется. Используется для измерений регистров накопления».
  Поэтому в паре вид регистра принудительно `Turnovers` (`Обороты`).
- `DocumentMap` (`СоответствиеДокументам`) и `RegisterRecordsMap`
  (`СоответствиеДвижениям`) — справка: «Используется для последовательностей».
  Значит, это свойства `SequenceDimension`, а не измерения регистра
  накопления; в шаблоне они остались только у `Sequences`.
- `RegisterDimension` (`ИзмерениеРегистра`) — «Используется для перерасчета»,
  `LeadingRegisterData` (`ДанныеВедущихРегистров`) — «Используется для
  перерасчетов». Оба принадлежат `RecalculationDimension`, а не `Dimension`
  регистра.
- `TemplateType` — inline-свойство, а тело макета — `@ExternalProperty`:
  `.xml` для табличного/СКД, `.txt` для текстового, `.html`, `.bin`.
- `Column.References` у журнала документов ссылается на **поля** документов
  (`Document.X.Attribute.Y`), а не на сами документы. Иначе платформа
  отвергает графу: «Не задано содержимое графы журнала». Ссылка должна
  указывать на реквизит, который реально есть у зарегистрированного
  документа (`Document.Документ_UpdateDBCfg.Attribute.Реквизит_UpdateDBCfg`).
- У оборотного регистра накопления (`RegisterType = Turnovers`) стандартные
  реквизиты есть: `Active`, `LineNumber`, `Recorder`, `Period`. Реквизита
  `RecordType` в их составе нет (он есть у регистра остатков). Поэтому в паре
  `UseInTotals` из блока `StandardAttributes` убирается только `RecordType`.
- `IncludeConfigurationExtensions` требует `DistributedInfoBase = true`
  (зависимость из модели); в паре это постоянный компаньон обеих сторон.
- `MainFilterOnPeriod` требует периодичности (`InformationRegisterPeriodicity`);
  в паре обе стороны получают `Day`.
- `CharacteristicExtValues` требует, чтобы `Type` плана видов характеристик
  включал тип значения; для пары «пусто → ссылка» `Type` одинаков на обеих
  сторонах.

Отдельно измерено и исключено из пар:

- `AccumulationRegister.AdditionalIndexes` — `/CompareCfg` не печатает объект,
  у которого изменился только дополнительный индекс (группа C).
- `FillValue` типизирован по владельцу:
  - у стандартного реквизита (`StandardAttribute.Code`) — строка:
    `TestData\TEST123\FillValue\XML\ПланВидовРасчета1/2` (`123` / `Тест`,
    `xsi:type="xs:string"`);
  - у признака учёта (`AccountingFlag`, `ExtDimensionAccountingFlag`) —
    булево: `TestData\TEST123\FillValue\XML\ПланСчетов1.xml`
    (`ПризнакУчета2` и `ПризнакУчетаСубконто2` имеют
    `<xr:FillValue xsi:type="xs:boolean">true</xr:FillValue>`).
  В helper-плане счетов теперь два признака каждого вида: `ПризнакУчета1/2`
  и `ПризнакУчетаСубконто1/2`; у второго FillValue = `true`.
- `Cube.Dimension.FillValue` / `FillFromFillingValue` — в 8.3.27
  измерение куба принимает только `ExternalDataSourceCubeDimensionTableRef`.
  Вариант из `EDSA\XML220` с `<v8:TypeSet>cfg:DefinedType...` в 8.3.27
  отвергается: Конфигуратор на **самом референсе** пишет
  `Недопустимый тип` / `Не указан тип измерения`. Поэтому референс снят
  на платформе, где `TypeSet` в измерении куба поддерживается.
  Для ссылочного измерения строковый `FillValue` не сохраняется
  (в выгрузке остаётся `xsi:nil`), а `FillFromFillingValue=true`
  валит импорт.

Остаются вне пары только вложенные виды, которые `gen pair` не обходит
(матрица строит детей одного уровня от корневого вида):

- `DimensionTable.UnfilledParentValue` — `ExternalDataSource → Cube → DimensionTable`;
- `Resource.NameInDataSource` — `ExternalDataSource → Cube → Resource`;
- `Recalculation.DataLockControlMode` — `CalculationRegister → Recalculation`;
- `Dimension.RegisterDimension`, `Dimension.LeadingRegisterData` —
  `CalculationRegister → Recalculation → Dimension`.

## Что показал аудит

Для каждого вида собиралась пара конфигураций (`left`/`right`) с одним отличием на свойство, плюс кейсы внешних тел (`Ext/*`). Платформа импортировала `left`, собирала `.cf`, делала обратную выгрузку обеих сторон и сравнивала с нашим XML. Пустой diff — `platform_proven`.

- **Отвергнутых платформой видов нет.** Все 48 корневых видов импортируются; отказов импорта на финальном коде не осталось.
- **Файлов только у нас нет.** Ни один `Ext/*`, модуль, справка, макет или тело не потерялись при обратной выгрузке.
- **Файлов только у платформы нет.** Платформа не добавляла собственных файлов, которых не было во входе.
- **Побайтовых различий нет** у 47 видов. `AccumulationRegister` — единственное исключение, и это ограничение `/CompareCfg`, а не генерации (см. раздел вида).

Причины, найденные и устранённые по ходу аудита:

1. Отступы шаблонов и вложенных фрагментов (`StandardAttribute`, `Type`, `Content`, одно- и многострочные значения).
2. `Configuration.xml`: поля расширений только для 2.21; `BinaryDataStorageMode` на платформенном месте; канонический порядок `ChildObjects` для `Bot` и `WebSocketClient`.
3. Порядок ссылок по uuid: `RegisterRecords`, `Content` плана обмена, `CommonAttribute.Content`.
4. `PeriodAdjustment` у регистра бухгалтерии — появляется при `PeriodAdjustmentLength != -1`.
5. `AdditionalIndexes`: индекс строится по реальному полю объекта (у непериодического регистра `Period` нет).
6. `FormType`: обычная форма — `Ext/Form.bin` (взят из `Пробелы1` как есть), управляемая — `Ext/Form.xml`.
7. `Ext/Help`: платформенная HTML-обёртка, включая состояния `filled`/`varied`.
8. `FillValue`: пустое значение типизировано строкой только у строкового реквизита, иначе `xsi:nil`.
9. `Picture.zip`: фиксированное время внутри архива.

## Сводка по видам

| Вид | Статус | Объектов | Только у нас | Только у платформы | Различий |
|---|---|---:|---:|---:|---:|
| AccountingRegister | proven | 147 | 0 | 0 | 0 |
| AccumulationRegister | failed | — | 0 | 0 | 0 |
| Bot | proven | 6 | 0 | 0 | 0 |
| BusinessProcess | proven | 202 | 0 | 0 | 0 |
| CalculationRegister | proven | 252 | 0 | 0 | 0 |
| Catalog | proven | 255 | 0 | 0 | 0 |
| ChartOfAccounts | proven | 344 | 0 | 0 | 0 |
| ChartOfCalculationTypes | proven | 408 | 0 | 0 | 0 |
| ChartOfCharacteristicTypes | proven | 250 | 0 | 0 | 0 |
| CommandGroup | proven | 4 | 0 | 0 | 0 |
| CommonAttribute | proven | 28 | 0 | 0 | 0 |
| CommonCommand | proven | 17 | 0 | 0 | 0 |
| CommonForm | proven | 9 | 0 | 0 | 0 |
| CommonModule | proven | 12 | 0 | 0 | 0 |
| CommonPicture | proven | 5 | 0 | 0 | 0 |
| CommonTemplate | proven | 3 | 0 | 0 | 0 |
| Constant | proven | 31 | 0 | 0 | 0 |
| DataProcessor | proven | 15 | 0 | 0 | 0 |
| DefinedType | proven | 1 | 0 | 0 | 0 |
| Document | proven | 158 | 0 | 0 | 0 |
| DocumentJournal | proven | 151 | 0 | 0 | 0 |
| DocumentNumerator | proven | 5 | 0 | 0 | 0 |
| Enum | proven | 56 | 0 | 0 | 0 |
| EventSubscription | proven | 3 | 0 | 0 | 0 |
| ExchangePlan | proven | 225 | 0 | 0 | 0 |
| ExternalDataSource | proven | 1 | 0 | 0 | 0 |
| FilterCriterion | proven | 9 | 0 | 0 | 0 |
| FunctionalOption | proven | 2 | 0 | 0 | 0 |
| FunctionalOptionsParameter | proven | 1 | 0 | 0 | 0 |
| HTTPService | proven | 7 | 0 | 0 | 0 |
| InformationRegister | proven | 112 | 0 | 0 | 0 |
| IntegrationService | proven | 5 | 0 | 0 | 0 |
| Interface | proven | 1 | 0 | 0 | 0 |
| Language | proven | 1 | 0 | 0 | 0 |
| Report | proven | 15 | 0 | 0 | 0 |
| Role | proven | 3 | 0 | 0 | 0 |
| ScheduledJob | proven | 10 | 0 | 0 | 0 |
| Sequence | proven | 7 | 0 | 0 | 0 |
| SessionParameter | proven | 1 | 0 | 0 | 0 |
| SettingsStorage | proven | 4 | 0 | 0 | 0 |
| Style | proven | 3 | 0 | 0 | 0 |
| StyleItem | proven | 1 | 0 | 0 | 0 |
| Subsystem | proven | 11 | 0 | 0 | 0 |
| Task | proven | 223 | 0 | 0 | 0 |
| WebService | proven | 9 | 0 | 0 | 0 |
| WebSocketClient | proven | 12 | 0 | 0 | 0 |
| WSReference | proven | 4 | 0 | 0 | 0 |
| XDTOPackage | proven | 4 | 0 | 0 | 0 |

## AccountingRegister — proven

Объектов в наборе: 147, исключено свойств: 18.

- left: расхождений нет
- right: расхождений нет

## AccumulationRegister — failed

Платформа **принимает и сохраняет** `AdditionalIndexes`: обратная выгрузка содержит тот же индекс (проверено отдельным прогоном, файл совпадает). Не подтверждается только дельта: `/CompareCfg` не выводит объект, у которого изменился лишь дополнительный индекс. Это ограничение сравнения платформы 8.3.27.2214, а не отказ XML.

Отказ/ошибка платформы:

```text
набор не доказан: набор изменённых объектов не совпал: нет [AccumulationRegister_fae9d47f279050729a3ce5b2f63c8b4a], лишние []
рабочий каталог сохранён: scratch\verify\AccumulationRegister
```

- сравнение файлов не выполнялось (проверка остановилась на дельте)

## Bot — proven

Объектов в наборе: 6, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## BusinessProcess — proven

Объектов в наборе: 202, исключено свойств: 12.

- left: расхождений нет
- right: расхождений нет

## CalculationRegister — proven

Объектов в наборе: 252, исключено свойств: 31.

- left: расхождений нет
- right: расхождений нет

## Catalog — proven

Объектов в наборе: 255, исключено свойств: 20.

- left: расхождений нет
- right: расхождений нет

## ChartOfAccounts — proven

Объектов в наборе: 344, исключено свойств: 13.

- left: расхождений нет
- right: расхождений нет

## ChartOfCalculationTypes — proven

Объектов в наборе: 408, исключено свойств: 14.

- left: расхождений нет
- right: расхождений нет

## ChartOfCharacteristicTypes — proven

Объектов в наборе: 250, исключено свойств: 16.

- left: расхождений нет
- right: расхождений нет

## CommandGroup — proven

Объектов в наборе: 4, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## CommonAttribute — proven

Объектов в наборе: 28, исключено свойств: 9.

- left: расхождений нет
- right: расхождений нет

## CommonCommand — proven

Объектов в наборе: 17, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## CommonForm — proven

Объектов в наборе: 9, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## CommonModule — proven

Объектов в наборе: 12, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## CommonPicture — proven

Объектов в наборе: 5, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## CommonTemplate — proven

Объектов в наборе: 3, исключено свойств: 3.

- left: расхождений нет
- right: расхождений нет

## Constant — proven

Объектов в наборе: 31, исключено свойств: 6.

- left: расхождений нет
- right: расхождений нет

## DataProcessor — proven

Объектов в наборе: 15, исключено свойств: 4.

- left: расхождений нет
- right: расхождений нет

## DefinedType — proven

Объектов в наборе: 1, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Document — proven

Объектов в наборе: 158, исключено свойств: 13.

- left: расхождений нет
- right: расхождений нет

## DocumentJournal — proven

Объектов в наборе: 151, исключено свойств: 5.

- left: расхождений нет
- right: расхождений нет

## DocumentNumerator — proven

Объектов в наборе: 5, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Enum — proven

Объектов в наборе: 56, исключено свойств: 8.

- left: расхождений нет
- right: расхождений нет

## EventSubscription — proven

Объектов в наборе: 3, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## ExchangePlan — proven

Объектов в наборе: 225, исключено свойств: 12.

- left: расхождений нет
- right: расхождений нет

## ExternalDataSource — proven

Объектов в наборе: 1, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## FilterCriterion — proven

Объектов в наборе: 9, исключено свойств: 5.

- left: расхождений нет
- right: расхождений нет

## FunctionalOption — proven

Объектов в наборе: 2, исключено свойств: 3.

- left: расхождений нет
- right: расхождений нет

## FunctionalOptionsParameter — proven

У вида нет свойств, пригодных для пары: единственное содержательное `Use` — `MDListType`, ссылочный тип исключается парной матрицей. Проверен отдельным прогоном одного объекта: импорт → обратная выгрузка → сравнение.

Объектов в наборе: 1, исключено свойств: 0.

- left: расхождений нет

## HTTPService — proven

Объектов в наборе: 7, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## InformationRegister — proven

Объектов в наборе: 112, исключено свойств: 16.

- left: расхождений нет
- right: расхождений нет

## IntegrationService — proven

Объектов в наборе: 5, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Interface — proven

Объектов в наборе: 1, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Language — proven

Объектов в наборе: 1, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Report — proven

Объектов в наборе: 15, исключено свойств: 9.

- left: расхождений нет
- right: расхождений нет

## Role — proven

Объектов в наборе: 3, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## ScheduledJob — proven

Объектов в наборе: 10, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Sequence — proven

Объектов в наборе: 7, исключено свойств: 4.

- left: расхождений нет
- right: расхождений нет

## SessionParameter — proven

Объектов в наборе: 1, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## SettingsStorage — proven

Объектов в наборе: 4, исключено свойств: 6.

- left: расхождений нет
- right: расхождений нет

## Style — proven

Объектов в наборе: 3, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## StyleItem — proven

Объектов в наборе: 1, исключено свойств: 3.

- left: расхождений нет
- right: расхождений нет

## Subsystem — proven

Объектов в наборе: 11, исключено свойств: 3.

- left: расхождений нет
- right: расхождений нет

## Task — proven

Объектов в наборе: 223, исключено свойств: 13.

- left: расхождений нет
- right: расхождений нет

## WebService — proven

Объектов в наборе: 9, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## WebSocketClient — proven

Объектов в наборе: 12, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## WSReference — proven

Объектов в наборе: 4, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## XDTOPackage — proven

Объектов в наборе: 4, исключено свойств: 2.

- left: расхождений нет
- right: расхождений нет

## Ограничения

- `AccumulationRegister`: `/CompareCfg` не видит изменения только в `AdditionalIndexes`; файл при этом платформа сохраняет. Кейс оставлен, помечен как ограничение сравнения.
- `FunctionalOptionsParameter`: нет свойств для пары; проверен одним объектом.
- Свойства-ссылки (`FieldList`, `MDObjectRef`, `MDListType`) и `selfPaths` в пары не входят — их значения строятся от имени варианта. Они перечислены в `excluded` каждого набора.
- Проверка не покрывает полную матрицу значений: на вид берётся `--limit 2` (одна пара на свойство) и тела `Ext/*`.

## Методика

Для каждого корневого вида собирался парный набор (`gen pairs --limit 2 --bodies --verify`): свойства по одному значению на свойство, плюс кейсы внешних тел (`Ext/*`). Платформа импортировала `left/`, собирала `.cf`, затем выгружала обе стороны обратно в `left_platform/` и `right_platform/`. Сравнение — побайтовое, кроме `ConfigDumpInfo.xml` и `WSDefinition.xml` (служебные).

