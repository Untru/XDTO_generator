# Политика записи текста (G3-034)

Одна политика на весь проект — `xgen/textio.py`. Иначе один и тот же файл
отличается на 2–3 байта, и побайтовое сравнение перестаёт быть
доказательством.

## Правило

| Семейство | BOM | Перевод строки | Завершающий перевод |
|---|---|---|---|
| XML выгрузки | да | CRLF | нет |
| BSL-модуль | да | CRLF | нет |
| HTML справки | да | LF | нет |
| Двоичные (`zip`, `bin`) | — | — | как есть |

Проверено на выгрузках 8.3.27.2214:

- объектный XML и `Configuration.xml` — BOM, CRLF, без завершающего `CRLF`;
- `Ext/Predefined.xml`, `Ext/AdditionalIndexes.xml`, `Ext/Picture.xml`,
  `Ext/Schedule.xml`, `Ext/Content.xml`, `Ext/Template.xml` — так же;
- `Ext/ObjectModule.bsl`, `Ext/ManagerModule.bsl` — BOM, CRLF, без
  завершающего перевода;
- `Ext/Help/ru.html` — BOM, **LF**, без завершающего перевода.

## Где применяется

`textio.write_xml`, `textio.write_bsl`, `textio.write_html`,
`textio.write_body` (по расширению) и `textio.write_binary`.

Все сборщики переведены на них:

- `generate.build_object`, `generate.build_configuration`;
- `commands/gen.py`;
- `commands/combine.py`;
- `bodies/files.py`.

JSON-манифесты и отчёты пишутся как раньше: это не выгрузка платформы.

## Что это исправило

| Файл | Было | Стало |
|---|---|---|
| `CommonTemplate/Ext/Template.xml` | 1474 (без BOM) | 1477, совпало |
| `Predefined.xml` | 538 (лишний CRLF) | 536, совпало |
| `AdditionalIndexes.xml` | без BOM | 570, совпало |
| `Picture.xml` + `Picture.zip` | без BOM | 377 / 1495, совпало |
| `Schedule.xml` | без BOM | 651, совпало |
| `Content.xml` | без BOM | 265, совпало |
| `Rights.xml` | без BOM | 1398, совпало |
| `ObjectModule.bsl` | — | 37, совпало |
| `Language.xml` | — | 1251, совпало |

## Границы

Политика отвечает только за байты **обвязки** (BOM/переводы строк). Она не
делает содержимое автоматически равным платформенному:

- объектный XML может отличаться порядком/набором умолчаний — это
  нормализация платформы, отдельная тема;
- `Help/ru.html` и `WSDefinition.xml` у нас заглушки, поэтому отличаются
  содержимым, а не BOM;
- `Configuration.xml` может отличаться позицией свойств (например,
  `BinaryDataStorageMode`) — это порядок, не политика записи.

Для проверки байтов сравнивать нужно **именно файлы одного семейства**:
XML с XML, BSL с BSL, HTML с HTML.
