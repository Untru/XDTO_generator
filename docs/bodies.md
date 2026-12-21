# Внешние тела: что уже пишется

Состояние после блока «тела». Проверка — DESIGNER
`LoadConfigFromFiles` → `DumpConfigToFiles` на узких наборах.

## Готово

| Свойство | Куда | Виды | Проверка |
|---|---|---|---|
| `AdditionalIndexes` | `Ext/AdditionalIndexes.xml` | 14 видов XDTO | 727 тел, все совпали |
| `Predefined` | `Ext/Predefined.xml` | Catalog, ChartOfAccounts, ChartOfCalculationTypes, ChartOfCharacteristicTypes | 8/8 совпали |
| `Template` (ребёнок) | `Templates/<И>/Ext/Template.xml` | все родители с макетами | 1/1 совпал |
| `Template` (CommonTemplate) | `Ext/Template.xml` | CommonTemplate | совпал, 1477 Б |
| `Picture` | `Ext/Picture.xml` + `Ext/Picture/Picture.zip` | CommonPicture | XML и zip совпали |
| `Schedule` | `Ext/Schedule.xml` | ScheduledJob | совпал, 651 Б |
| `Content` | `Ext/Content.xml` | ExchangePlan | совпал, 265 Б |

`Predefined` и `Template`-ребёнок пишет матрица (`generate`), остальные —
`xgen/bodies/files.py`. Учёт в `coverage` теперь по виду: `Template`
закрыт и для `CommonTemplate`, и для ребёнка, а `AdditionalIndexes` —
только там, где есть карта полей.

## Осталось

| Свойство | Почему не сделано |
|---|---|
| `Subsystem.CommandInterface` | Пустое тело платформа выбрасывает. Непустое требует реальной команды: `CommonCommand.<Имя>` в одиночной конфигурации даёт `Неизвестная команда`. Нужен companion-команда или ссылка на команду объекта. |
| `Configuration.CommandInterface` | То же; плюс тело корня пишется не через `build_object`. |
| `Aggregates` | Крупный формат агрегатов регистра накопления. |
| `Flowchart` | Крупный формат бизнес-процесса. |
| `Style` | Тело стиля (цвета/шрифты/рамки) — отдельный разбор. |
| `Package` | Двоичная схема XDTO-пакета. |
| `Configuration`: `ParentConfigurations`, `MobileClientSignature`, `MobileClientSign`, `HomePageWorkArea`, `StartPageWorkingArea` | Служебные тела расширений/мобильного клиента; нужен отдельный сценарий. |

## Вывод

Из «тел без продюсера» закрыты все, у которых формат подтверждён
платформой и не требует companion-объектов. Оставшиеся — либо крупные
бинарные форматы, либо тела, ссылающиеся на объекты, которых в минимальной
конфигурации нет.
