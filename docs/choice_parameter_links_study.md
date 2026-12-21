# Связи параметров выбора и LinkByType в корпусах

## cf_xml_compare/УСК\platform

файлов: 3080, с ChoiceParameterLinks: 2, с LinkByType: 1
связей: 2, TypeLink: 1

**префиксы имён:**
- `Отбор` — 2

**точные имена:**
- `Отбор.Владелец` — 2

**ValueChange:**
- `Clear` — 2

**форма DataPath:**
- `Attribute` — 2

**владельцы:**
- `Attribute:Чат` — 1
- `Attribute:Подразделение` — 1

**LinkItem:**
- `0` — 1

**форма DataPath у TypeLink:**
- `TabularSection` — 1

**Примеры связей:**
- `Catalogs/УБТ_СценарииБотовTelegram.xml` / `Attribute.Чат`: Name=`Отбор.Владелец`, DataPath=`Catalog.УБТ_СценарииБотовTelegram.Attribute.Бот`, Change=`Clear`
- `Documents/кнэТантьемыПремии.xml` / `Attribute.Подразделение`: Name=`Отбор.Владелец`, DataPath=`Document.кнэТантьемыПремии.Attribute.Организация`, Change=`Clear`

**Примеры TypeLink:**
- `DataProcessors/СМС_отправка.xml` / `Attribute.Телефон`: DataPath=`DataProcessor.СМС_отправка.TabularSection.Получатели.Attribute.Получатель`, LinkItem=`0`

## cf_xml_compare/УПП\platform

файлов: 6498, с ChoiceParameterLinks: 83, с LinkByType: 3
связей: 359, TypeLink: 10

**префиксы имён:**
- `Отбор` — 307
- `ОрганизацияЕГАИС` — 21
- `Номенклатура` — 9
- `Организация` — 6
- `ПервичныйДокумент` — 5
- `Операция` — 3
- `ВидАлкогольнойПродукцииЕГАИС` — 1
- `ИмпортерЕГАИС` — 1
- `КрепостьЕГАИС` — 1
- `НаименованиеНоменклатурыЕГАИС` — 1
- `ПолноеНаименованиеНоменклатурыЕГАИС` — 1
- `ОбъемЕГАИС` — 1

**точные имена:**
- `Отбор.Владелец` — 132
- `Отбор.Организация` — 70
- `Отбор.Контрагент` — 25
- `ОрганизацияЕГАИС` — 21
- `Отбор.ДоговорКонтрагента` — 20
- `Номенклатура` — 9
- `Отбор.АлкогольнаяПродукция` — 9
- `Отбор.Партнер` — 7
- `Отбор.Номенклатура` — 6
- `Отбор.Характеристика` — 6
- `Организация` — 6
- `ПервичныйДокумент` — 5

**ValueChange:**
- `Clear` — 336
- `DontChange` — 23

**форма DataPath:**
- `Attribute` — 211
- `TabularSection` — 103
- `plain` — 20
- `StandardAttribute` — 15
- `Dimension` — 10

**владельцы:**
- `Attribute:ДоговорКонтрагента` — 27
- `Attribute:ЗаказПокупателя` — 27
- `Attribute:ЕдиницаИзмерения` — 26
- `Attribute:Справка2` — 22
- `Attribute:ХарактеристикаНоменклатуры` — 18
- `Attribute:ЗаказПоставщику` — 17
- `Attribute:ЕдиницаИзмеренияМест` — 15
- `Attribute:Сделка` — 14
- `Attribute:СерияНоменклатуры` — 13
- `Attribute:Заказ` — 11
- `Attribute:ПодтверждающийДокумент` — 8
- `Attribute:ВнутреннийЗаказ` — 8

**LinkItem:**
- `1` — 4
- `2` — 3
- `3` — 3

**форма DataPath у TypeLink:**
- `TabularSection` — 9
- `Attribute` — 1

**Примеры связей:**
- `AccumulationRegisters/АвансовыеПлатежиИностранцевПоНДФЛ.xml` / `Attribute.КодДохода`: Name=`Отбор.СтавкаНалогообложенияРезидента`, DataPath=`AccumulationRegister.АвансовыеПлатежиИностранцевПоНДФЛ.Attribute.СтавкаНалогообложенияРезидента`, Change=`Clear`
- `AccumulationRegisters/ДвиженияСерийТоваров.xml` / `Dimension.Серия`: Name=`Номенклатура`, DataPath=`AccumulationRegister.ДвиженияСерийТоваров.Dimension.Номенклатура`, Change=`Clear`
- `AccumulationRegisters/ДвиженияСерийТоваров.xml` / `Dimension.Характеристика`: Name=`Номенклатура`, DataPath=`AccumulationRegister.ДвиженияСерийТоваров.Dimension.Номенклатура`, Change=`Clear`
- `AccumulationRegisters/ДвиженияСерийТоваров.xml` / `Dimension.ХарактеристикаПолучателя`: Name=`Номенклатура`, DataPath=`AccumulationRegister.ДвиженияСерийТоваров.Dimension.Номенклатура`, Change=`Clear`
- `Catalogs/БанковскиеСчета.xml` / `Attribute.ГосударственныйКонтракт`: Name=`Отбор.УполномоченныйБанк`, DataPath=`Catalog.БанковскиеСчета.Attribute.Банк`, Change=`Clear`
- `Catalogs/ДоговорыКонтрагентов.xml` / `Attribute.ТипЦен`: Name=`Отбор.Владелец`, DataPath=`Catalog.ДоговорыКонтрагентов.StandardAttribute.Owner`, Change=`Clear`
- `Catalogs/КлассификаторАлкогольнойПродукцииЕГАИС.xml` / `Attribute.УдалитьНоменклатура`: Name=`ВидАлкогольнойПродукцииЕГАИС`, DataPath=`Catalog.КлассификаторАлкогольнойПродукцииЕГАИС.Attribute.ВидПродукции`, Change=`DontChange`
- `Catalogs/КлассификаторАлкогольнойПродукцииЕГАИС.xml` / `Attribute.УдалитьНоменклатура`: Name=`ИмпортерЕГАИС`, DataPath=`Catalog.КлассификаторАлкогольнойПродукцииЕГАИС.Attribute.Импортер`, Change=`DontChange`

**Примеры TypeLink:**
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.Субконто1`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчета`, LinkItem=`1`
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.Субконто2`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчета`, LinkItem=`2`
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.Субконто3`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчета`, LinkItem=`3`
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.СубконтоНУ1`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчетаНУ`, LinkItem=`1`
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.СубконтоНУ2`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчетаНУ`, LinkItem=`2`
- `Catalogs/СпособыРаспределенияЗатратНаВыпуск.xml` / `Attribute.СубконтоНУ3`: DataPath=`Catalog.СпособыРаспределенияЗатратНаВыпуск.TabularSection.БазаРаспределенияНаРезультат.Attribute.СчетУчетаНУ`, LinkItem=`3`
- `Documents/НачислениеЕНП.xml` / `Attribute.Субконто1`: DataPath=`Document.НачислениеЕНП.TabularSection.РасшифровкаНалогов.Attribute.СчетУчета`, LinkItem=`1`
- `Documents/НачислениеЕНП.xml` / `Attribute.Субконто2`: DataPath=`Document.НачислениеЕНП.TabularSection.РасшифровкаНалогов.Attribute.СчетУчета`, LinkItem=`2`

## cf_xml_compare/1cv8_199\platform

файлов: 18037, с ChoiceParameterLinks: 548, с LinkByType: 84
связей: 2623, TypeLink: 309

**префиксы имён:**
- `Отбор` — 2453
- `Организация` — 27
- `ОрганизацияЕГАИС` — 26
- `МесяцНачисления` — 12
- `Период` — 12
- `ХозяйствующийСубъект` — 11
- `ВладелецФайла` — 10
- `Контрагент` — 8
- `ПервичныйДокумент` — 7
- `Номенклатура` — 6
- `НалоговыйПериод` — 6
- `КодДохода` — 4

**точные имена:**
- `Отбор.Организация` — 1029
- `Отбор.Владелец` — 884
- `Отбор.Контрагент` — 106
- `Отбор.ДоговорКонтрагента` — 47
- `Отбор.Валюта` — 47
- `Отбор.ГоловнаяОрганизация` — 29
- `Отбор.ТекущаяОрганизация` — 29
- `Отбор.Сотрудник` — 28
- `Организация` — 27
- `ОрганизацияЕГАИС` — 26
- `Отбор.ДатаПримененияОтбора` — 20
- `Отбор.БНФОСчетУчетаРасчетов` — 18

**ValueChange:**
- `Clear` — 2370
- `DontChange` — 253

**форма DataPath:**
- `Attribute` — 1657
- `TabularSection` — 441
- `plain` — 258
- `Dimension` — 194
- `StandardAttribute` — 65
- `Resource` — 8

**владельцы:**
- `Attribute:ДоговорКонтрагента` — 270
- `Attribute:Значение` — 144
- `Attribute:ПодразделениеОрганизации` — 117
- `Attribute:Сотрудник` — 110
- `Attribute:ЗначениеАналитики` — 65
- `Attribute:Подразделение` — 61
- `Attribute:СчетФактура` — 56
- `Attribute:ДокументОснование` — 52
- `Attribute:СчетУчета` — 50
- `Attribute:ФизическоеЛицо` — 50
- `Attribute:СчетУчетаРасчетовСКонтрагентом` — 32
- `Attribute:РасчетныйДокумент` — 31

**LinkItem:**
- `1` — 127
- `2` — 75
- `3` — 75
- `0` — 32

**форма DataPath у TypeLink:**
- `TabularSection` — 121
- `Attribute` — 101
- `plain` — 40
- `Dimension` — 29
- `Resource` — 18

**Примеры связей:**
- `AccountingRegisters/БНФОБанковский.xml` / `Dimension.Подразделение`: Name=`Отбор.Владелец`, DataPath=`AccountingRegister.БНФОБанковский.Dimension.Организация`, Change=`Clear`
- `AccountingRegisters/БНФОБанковский.xml` / `Dimension.СчетАналитическогоУчета`: Name=`Отбор.Владелец`, DataPath=`AccountingRegister.БНФОБанковский.StandardAttribute.Account`, Change=`Clear`
- `AccountingRegisters/Хозрасчетный.xml` / `Dimension.Подразделение`: Name=`Отбор.Владелец`, DataPath=`AccountingRegister.Хозрасчетный.Dimension.Организация`, Change=`Clear`
- `AccumulationRegisters/АвансовыеПлатежиИностранцевПоНДФЛ.xml` / `Attribute.КодДохода`: Name=`Отбор.СтавкаНалогообложенияРезидента`, DataPath=`AccumulationRegister.АвансовыеПлатежиИностранцевПоНДФЛ.Attribute.СтавкаНалогообложенияРезидента`, Change=`Clear`
- `AccumulationRegisters/БНФООборотыСПОД.xml` / `Attribute.КорреспондентскийСчетАналитическогоУчета`: Name=`Отбор.Организация`, DataPath=`AccumulationRegister.БНФООборотыСПОД.Dimension.Организация`, Change=`Clear`
- `AccumulationRegisters/БНФООборотыСПОД.xml` / `Attribute.КорреспондентскийСчетАналитическогоУчета`: Name=`Отбор.Владелец`, DataPath=`AccumulationRegister.БНФООборотыСПОД.Dimension.СчетДт`, Change=`Clear`
- `AccumulationRegisters/БНФООборотыСПОД.xml` / `Attribute.ВидСубконтоДт1`: Name=`Отбор.Организация`, DataPath=`0:0b061ce9-883e-4d2b-93e3-3e54cb44ca3b`, Change=`Clear`
- `AccumulationRegisters/БНФООборотыСПОД.xml` / `Attribute.ВидСубконтоДт1`: Name=`Отбор.АХДКОСчетУчетаРасчетов`, DataPath=`0:fe76fc22-ed4d-4175-80d0-a636beb5e76f/0:93dda6d4-fd96-4d29-9e7e-bf603ff9df97`, Change=`Clear`

**Примеры TypeLink:**
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.Субконто1`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`1`
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.Субконто2`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`2`
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.Субконто3`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`3`
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.БНФОСубконто1`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`1`
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.БНФОСубконто2`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`1`
- `AccumulationRegisters/ОтложенныеКурсовыеРазницы.xml` / `Dimension.БНФОСубконто3`: DataPath=`AccumulationRegister.ОтложенныеКурсовыеРазницы.Dimension.Счет`, LinkItem=`1`
- `Catalogs/КлючиАналитикиУчетаЗатрат.xml` / `Attribute.Субконто1`: DataPath=`Catalog.КлючиАналитикиУчетаЗатрат.Attribute.СчетЗатрат`, LinkItem=`1`
- `Catalogs/КлючиАналитикиУчетаЗатрат.xml` / `Attribute.Субконто2`: DataPath=`Catalog.КлючиАналитикиУчетаЗатрат.Attribute.СчетЗатрат`, LinkItem=`2`


## Что реализовано по итогам

- ChoiceParameterLinks: три варианта — Отбор.Владелец + StandardAttribute.Ref,
  пара Отбор.Владелец/Отбор.ПометкаУдаления, и ПользовательскийПараметр
  с путём к проверяемому реквизиту/ресурсу/измерению.
- LinkByType: LinkItem 0/1/2/3; для 1–3 путь ведёт к тому же
  реквизиту/измерению, для 0 — к StandardAttribute.Ref.
- Путь для реквизита ТЧ учитывает вложенность:
  TabularSection.<ТЧ>.Attribute.<реквизит>.

Проверка: Catalog --limit 4 и Document --limit 4 — DESIGNER 
c 0;
повторная выгрузка сохраняет имена, пути, ValueChange и LinkItem
без изменений (14 объектов в каждом наборе).
