# Digest матрицы: регресс без записи выгрузки

`xgen digest` считает хеши матрицы **в памяти** и сверяет их с JSON-эталоном.
На диск пишется только сам эталон и только по `--write`.

## Зачем

Матрица большая, а писать её на диск ради проверки «ничего не сломалось»
дорого. Digest ловит изменения там, где их не ждали:

- изменился порядок/состав вариантов;
- изменился текст объекта или тела;
- изменились `uuid`, маркер, синоним;
- изменилась политика записи (BOM/CRLF).

## Команды

Проверка (ничего не пишет, код возврата 1 при расхождении):

```bash
python -m xgen digest --kind Catalog --kind Document --limit 1 --version 8.3.27.2214
```

Обновление эталона (единственная запись):

```bash
python -m xgen digest --kind Catalog --kind Document --limit 1 \
    --version 8.3.27.2214 --write tests/fixtures/matrix_digest.json
```

Все виды (полный прогон — только по отдельному решению):

```bash
python -m xgen digest --all --version 8.3.27.2214 --write ...
```

## Что хешируется

Для каждого варианта:

- `name`, `property`, `marker`, `uuid`, `synonym`, `type` спецификации;
- байты объекта после `textio` (BOM/переводы строк);
- байты всех `extra_files` (формы, макеты, модули, предопределённые).

Порядок вариантов сохраняется: его изменение — тоже регресс.

## Эталон

`tests/fixtures/matrix_digest.json` — узкий набор:

```
Catalog, Document, InformationRegister, AccumulationRegister,
ChartOfAccounts, Report, CommonTemplate, HTTPService, WebService,
Sequence, DefinedType
```

`limit: 1`, версия `8.3.27.2214`. Тест `tests/test_digest.py` сверяет его с
текущим кодом; при другой версии платформы тест пропускается.

## Границы

Digest не заменяет платформенную пробу: он показывает, что **мы** изменили
поведение, а не что платформа его принимает. Для приёмки по-прежнему нужны
`xgen verify corpus`/DESIGNER.
