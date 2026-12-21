> Итог после исправления ExternalDataSource: все 48 видов собраны в одну
> конфигурацию (gen pairs --kind all) и проверены одним /CompareCfg:
> platform_proven, 4490 объектов на сторону, normalization чистая.
> Таблица ниже — история пофайлового аудита по видам.

# Аудит детей в парном режиме

Проверено видов: **48**.

| Итог | Видов |
|---|---:|
| `platform_proven` | 47 |
| `platform_normalized` | 0 |
| отказы/сбои | 1 |

## Сводка по видам

| Вид | Статус | Объектов | Исключено |
|---|---|---:|---:|
| AccountingRegister | platform_proven | 220 | 27 |
| AccumulationRegister | platform_proven | 196 | 24 |
| Bot | platform_proven | 2 | 2 |
| BusinessProcess | platform_proven | 262 | 14 |
| CalculationRegister | platform_proven | 325 | 39 |
| Catalog | platform_proven | 320 | 22 |
| ChartOfAccounts | platform_proven | 407 | 15 |
| ChartOfCalculationTypes | platform_proven | 471 | 16 |
| ChartOfCharacteristicTypes | platform_proven | 315 | 18 |
| CommandGroup | platform_proven | 4 | 2 |
| CommonAttribute | platform_proven | 28 | 9 |
| CommonCommand | platform_proven | 10 | 2 |
| CommonForm | platform_proven | 6 | 2 |
| CommonModule | platform_proven | 8 | 2 |
| CommonPicture | platform_proven | 2 | 2 |
| CommonTemplate | platform_proven | 1 | 0 |
| Constant | platform_proven | 23 | 6 |
| DataProcessor | platform_proven | 69 | 9 |
| DefinedType | platform_proven | 1 | 2 |
| Document | platform_proven | 221 | 15 |
| DocumentJournal | platform_proven | 164 | 7 |
| DocumentNumerator | platform_proven | 5 | 2 |
| Enum | platform_proven | 72 | 10 |
| EventSubscription | platform_proven | 3 | 2 |
| ExchangePlan | platform_proven | 285 | 14 |
| ExternalDataSource | failed | — | — |
| FilterCriterion | platform_proven | 21 | 6 |
| FunctionalOption | platform_proven | 2 | 3 |
| FunctionalOptionsParameter | platform_proven | 1 | 0 |
| HTTPService | platform_proven | 26 | 2 |
| InformationRegister | platform_proven | 197 | 24 |
| IntegrationService | platform_proven | 7 | 2 |
| Interface | platform_proven | 1 | 2 |
| Language | platform_proven | 1 | 2 |
| Report | platform_proven | 69 | 14 |
| Role | platform_proven | 1 | 0 |
| ScheduledJob | platform_proven | 7 | 2 |
| Sequence | platform_proven | 5 | 4 |
| SessionParameter | platform_proven | 1 | 2 |
| SettingsStorage | platform_proven | 7 | 8 |
| Style | platform_proven | 1 | 0 |
| StyleItem | platform_proven | 1 | 3 |
| Subsystem | platform_proven | 5 | 3 |
| Task | platform_proven | 313 | 15 |
| WebService | platform_proven | 16 | 2 |
| WebSocketClient | platform_proven | 8 | 2 |
| WSReference | platform_proven | 1 | 2 |
| XDTOPackage | platform_proven | 1 | 2 |

## ExternalDataSource — failed

```text
таймаут 1800 с
```

## Что проверялось

Для каждого вида собирался парный набор (`--limit 2`) со всеми детьми:
реквизиты, табличные части, реквизиты ТЧ, ресурсы/измерения/реквизиты
регистров, команды, формы, макеты, значения перечислений, дети
`ExternalDataSource` (таблицы, кубы, таблицы измерений, поля) и
цепочки сервисов (`URLTemplate.Method`, `Operation.Parameter`).

Для каждого типа детей — свойства, `absent-present` и `1-2`
(где платформа это показывает). Проверка — `/CompareCfg` плюс
побайтовая сверка входа с обратной выгрузкой.

