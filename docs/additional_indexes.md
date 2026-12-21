# Дополнительные индексы (`Ext/AdditionalIndexes.xml`)

Состояние на 8.3.27.2214. Источник формата — эталонный reader
`metadata_tools/TestData/ibcmd-rs/crates/ibcmd-dump-readers/src/additional_indexes.rs`;
проверка — DESIGNER `LoadConfigFromFiles` → `DumpConfigToFiles`.

## Что пишется

Для каждого объекта, у которого XDTO объявляет `AdditionalIndexes` как
`ExternalProperty`, создаётся `Ext/AdditionalIndexes.xml` с одним индексом
на таблицу владельца:

```xml
<AdditionalIndexes xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" version="2.20">
  <AdditionalIndex id="<uuid>">
    <Name>ИндексПоКоду</Name>
    <Table>Catalog.Имя</Table>
    <IndexedFields>
      <Field>Code</Field>
    </IndexedFields>
    <AdditionalFields/>
  </AdditionalIndex>
</AdditionalIndexes>
```

- `id` детерминирован (`det_uuid("AdditionalIndex", "<Вид>.<Имя>")`);
- `Table` — сам объект; табличные части пока не используются;
- поля индекса берутся из реквизитов/измерений/ресурсов объекта, если
  сборщик их знает; иначе — поле по умолчанию из
  `data/bodies/additional_indexes.json`.

## Виды по XDTO

`AdditionalIndexes` объявлен у 14 видов:

```
AccountingRegister, AccumulationRegister, BusinessProcess,
CalculationRegister, Catalog, ChartOfAccounts,
ChartOfCalculationTypes, ChartOfCharacteristicTypes, Document,
DocumentJournal, ExchangePlan, InformationRegister, Sequence, Task
```

## Проверка платформой

Собраны узкие наборы `combine --limit 1 --no-forms` и загружены DESIGNER:

| Набор | Тел `AdditionalIndexes` | Результат |
|---|---:|---|
| BusinessProcess + DocumentJournal + ExchangePlan + Sequence | 727 | `rc 0`, все 727 совпали после выгрузки |

Итог: **14 видов из 14** дали побайтово совпадающие тела в одном наборе.

## Особенности

- `Sequence` с полем `Number` платформа принимает, но **выбрасывает поле**
  при выгрузке; с `Period` — сохраняет. Поэтому по умолчанию для
  последовательности используется `Period`.
- Регистры в общем наборе индексируются по `Resource1` (ресурс из
  минимальных детей), справочники — по `Code`, документы/задачи — по `Date`.
- В корпусах (`XML_NEW`, `BNFO_XML`, `1cv8_199`) файлов
  `AdditionalIndexes.xml` нет, поэтому формат взят из эталонного reader'а,
  а не из примеров.
