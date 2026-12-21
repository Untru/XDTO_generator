"""Модель элементов управляемой формы из XSD (`data/forms_model.json`).

XSD `v8.1c.ru-8.3-xcf-logform.xsd` задаёт 36 видов элементов, их свойства
(с наследованием `Field`/`Group`/`Decoration`) и значения по умолчанию.
Это тот же принцип, что XDTO для метаданных: вид → свойства → домен.
"""

from __future__ import annotations

import json
from functools import lru_cache

from . import paths

# Сложные/структурные свойства: у них нет скалярного домена.
SKIP_FORMS = {"path", "color", "font", "picture"}

# Строковые свойства, значение которых — имя команды формы: без объявленной
# команды платформа отвергает форму.
SKIP_NAMES = {"CommandName"}


@lru_cache(maxsize=None)
def document() -> dict:
    return json.loads((paths.DATA / "forms_model.json").read_text(
        encoding="utf-8"))


@lru_cache(maxsize=None)
def kinds() -> tuple[str, ...]:
    return tuple(item["element"] for item in document()["kinds"])


def kind(name: str) -> dict:
    for item in document()["kinds"]:
        if item["element"] == name:
            return item
    raise KeyError("нет вида элемента формы: %s" % name)


def properties(name: str) -> list[dict]:
    return list(kind(name)["properties"])


def enums() -> dict:
    return document().get("enums") or {}


def domain(prop: dict, limit: int = 4) -> list[dict]:
    """Значения свойства: `[{text, xml, described}]`."""
    form = prop.get("form")
    default = prop.get("default")
    if form == "boolean":
        return [{"text": "true", "described": "true"},
                {"text": "false", "described": "false"}]
    if form == "number":
        try:
            base = int(default)
        except (TypeError, ValueError):
            base = 0
        return [{"text": str(base - 1), "described": str(base - 1)},
                {"text": str(base + 1), "described": str(base + 1)}]
    if form == "enum":
        values = enums().get(prop.get("type")) or []
        return [{"text": value, "described": value} for value in values[:limit]]
    if form == "localized":
        return [
            {"text": "", "xml": "", "described": "empty"},
            {"text": "", "described": "localized",
             "xml": "<v8:item><v8:lang>ru</v8:lang>"
                    "<v8:content>Значение</v8:content></v8:item>"},
        ]
    if form == "string":
        return [{"text": "Значение", "described": "Значение"},
                {"text": "Значение2", "described": "Значение2"}]
    return []


def is_testable(prop: dict) -> bool:
    return (prop.get("name") not in SKIP_NAMES
            and prop.get("form") in ("boolean", "number", "enum", "localized",
                                     "string"))
